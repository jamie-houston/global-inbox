// The Questions cards. One mod, shown twice by the layout: a 0 px `engine` block,
// always on, that notices questions, and the Questions tab that draws them. Recorded questions go
// through `task-session`; live session ones are answered with hc.
//
// Card sending, retry and the multi-question drafts are adapted from herdr-agent-ask 0.3.5 by
// sachin-philip (MIT, see LICENSE beside this file): mods/asks/main.js.
import { View, div } from "gpui-kit";
import { v_flex, h_flex, InputState, Input } from "gpui-base";
import { exec, hc, home, layout, props, run, setShared, shared, terminals, theme, window } from "herdr";
import { readState, update, stillAsking, stillIdle, liveTerminal, wizardOn, declinedOn, COUNT, STORED } from "./state.js";
import { Engine, fetchStored } from "./engine.js";
import * as lib from "./lib.js";

const UNDO_MS = 5000;
// how long to wait for the agent to react: hc holds a paste until nobody has typed there for ~3 s
const SETTLE_MS = 8000;
const one = (s) => (s ?? "").replace(/\s+/g, " ").trim();
const has = (node, id) => node?.id === id || (node?.children ?? []).some((c) => has(c, id));

export default class Questions extends View {
  init(_props, cx) {
    if (props()?.engine) return this.startEngine(cx);
    this.pending = new Map(); // id -> { label, timer }: not sent yet, Undo works
    this.busy = new Set();
    this.errors = new Map(); // key -> { msg, args } of a recorded answer that did not save
    this.open = new Set(); // recorded cards unfolded
    this.box = null; // { id, mode: answer | wrong | talk }
    this.laterFor = null;
    this.drafts = {}; // multi-question cards: { [ask.id]: { [index]: text } }
    this.input = InputState.new({ placeholder: "Type, then Enter" });
    this.input.on("submit", (_e, cx) => this.submit(cx));
  }

  startEngine(cx) {
    this.isEngine = true;
    const engine = new Engine();
    let tried = 0;
    cx.timer.every(1000, (cx) => {
      // only while a layout with the Questions tab is shown, so another layout's cards are left alone
      if (!has(layout(), "questions-tab")) return;
      engine.tick(cx);
      if (window()?.visible && Date.now() - tried >= 60000) {
        tried = Date.now();
        cx.spawn(async () => { await fetchStored(); });
      }
      const n = lib.count(this.live(), shared(STORED)?.list);
      if (shared(COUNT) !== n) setShared(COUNT, n);
    });
  }

  live() { return lib.liveCards(readState().asks, shared(STORED)?.list, terminals()); }

  set(id, patch) { update((s) => { const a = s.asks.find((x) => x.id === id); if (a) Object.assign(a, patch); }); }

  // --- Undo ---------------------------------------------------------------

  queue(id, label, send, cx) {
    this.pending.get(id)?.timer.cancel();
    this.box = null;
    this.laterFor = null;
    this.input.set_value("");
    this.pending.set(id, { label, timer: cx.timer.after(UNDO_MS, (cx) => { this.pending.delete(id); send(cx); cx.notify(); }) });
    cx.notify();
  }

  undo(id, cx) {
    this.pending.get(id)?.timer.cancel();
    this.pending.delete(id);
    cx.notify();
  }

  // --- recorded questions ---------------------------------------------------

  command(key, args, cx) {
    if (this.busy.has(key)) return;
    this.busy.add(key);
    this.errors.delete(key);
    cx.notify();
    cx.spawn(async (cx) => {
      let msg = null;
      try {
        const r = await exec(`${home()}/.local/bin/task-session`, args, { timeout: 240000 });
        if (r.code !== 0) msg = (r.stderr || r.stdout).trim().replace(/^task-session: /, "") || `exit ${r.code}`;
      } catch (e) {
        msg = String(e.message ?? e);
      }
      if (msg) this.errors.set(key, { msg: msg.slice(0, 300), args });
      await fetchStored();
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
    if (!box || (!text && box.mode !== "talk")) return;
    const q = (shared(STORED)?.list ?? []).find((x) => x.key === box.id);
    if (q) {
      if (box.mode === "talk") {
        this.box = null;
        this.input.set_value("");
        return this.command(q.key, ["talk", q.key, text], cx);
      }
      return this.save(q, text, box.mode === "wrong" ? `something is wrong: ${text}` : text, cx);
    }
    const ask = readState().asks.find((a) => a.id === box.id.split("#")[0]);
    if (!ask) return;
    const part = box.id.split("#")[1];
    if (part !== undefined) {
      (this.drafts[ask.id] ??= {})[part] = text;
      this.box = null;
      this.input.set_value("");
      return cx.notify();
    }
    const message = box.mode !== "talk" ? text : text
      ? `I want to discuss this before answering: ${text}\nReply, then ask me the question again.`
      : "I want to discuss this before answering, and have no words yet. Say in a few lines what it is about and what you would recommend, decide nothing, then ask me the question again.";
    this.queue(ask.id, text || "Discuss", (cx) => this.sendText(ask, message, cx), cx);
  }

  // --- session questions ----------------------------------------------------

  choose(ask, option, cx) {
    this.queue(ask.id, option.label, (cx) => this.press(ask, option, cx), cx);
  }

  async probe(address) {
    const r = await hc(["get", address, "--json"]);
    if (r.code !== 0) return null;
    const g = JSON.parse(r.stdout);
    const st = typeof g.status === "string" ? g.status : g.status?.state ?? null;
    return { state: g.state === "live" ? st : "gone", msg: typeof g.status === "object" ? g.status?.msg ?? "" : "", turn: g.turn ?? 0 };
  }

  // Probe every 400 ms until `done(g)` or the time is up; returns the last probe.
  async settle(address, sleep, done, ms = SETTLE_MS) {
    const until = Date.now() + ms;
    for (;;) {
      const g = await this.probe(address);
      if (!g || g.state === "gone" || done(g) || Date.now() >= until) return g;
      await sleep(400);
    }
  }

  // Several questions turned out to be on screen: say so and press nothing.
  async wizard(ask) {
    const r = await hc(["read", ask.address, "--json"]);
    const tabs = r.code === 0 ? wizardOn(JSON.parse(r.stdout).text ?? "") : null;
    if (!tabs) return false;
    this.set(ask.id, { state: "pending", wizard: true, options: [], recommended: null, chosen: null, error: null,
      question: `${tabs.length} questions in one dialog: ${tabs.join(" · ")}. Answer them in the terminal.` });
    return true;
  }

  // Press the option's number; Enter only if the dialog is still there.
  press(ask, option, cx) {
    // a prose question: the option is sent as a message, not pressed as a key
    if (ask.delivery === "send") return this.sendText(ask, option.send ?? option.label.replace(/\s*\(recommended\)\s*$/i, ""), cx);
    if (!stillAsking(ask)) return this.set(ask.id, { state: "stale", ended_at: Date.now() });
    const sentTurn = liveTerminal(ask.address)?.turn ?? ask.turn ?? 0;
    this.set(ask.id, { state: "sending", chosen: option, error: null, sent_turn: sentTurn, sent_at: Date.now() });
    const same = (g) => g.state === "blocked" && g.msg === ask.msg && g.turn <= sentTurn;
    this.deliver(ask, cx, async (sleep) => {
      // the screen first, every time (also on Retry): a tab bar means a key would answer the wrong one
      if (await this.wizard(ask)) return { wizard: true };
      let r = await hc(["keys", ask.address, String(option.n)]);
      if (r.code !== 0) throw new Error(one(r.stderr) || "Could not press the key");
      let g = await this.settle(ask.address, sleep, (g) => !same(g), 1500);
      if (g && same(g)) {
        if (await this.wizard(ask)) return { wizard: true };
        r = await hc(["keys", ask.address, "enter"]);
        if (r.code !== 0) throw new Error(one(r.stderr) || "Could not press Enter");
        g = await this.settle(ask.address, sleep, (g) => !same(g));
      }
      return g && same(g) ? { failed: true } : g;
    });
  }

  // Free text into a dialog, or a message to an agent that ended its turn.
  sendText(ask, text, cx) {
    const live = stillAsking(ask);
    if (!live && !stillIdle(ask)) return this.set(ask.id, { state: "stale", ended_at: Date.now() });
    const sentTurn = liveTerminal(ask.address)?.turn ?? ask.turn ?? 0;
    this.set(ask.id, { state: "sending", chosen: { text }, error: null, sent_turn: sentTurn, sent_at: Date.now() });
    const taken = (g) => g.turn > sentTurn || (live ? !(g.state === "blocked" && g.msg === ask.msg)
      : !(g.state === "idle" || g.state === "done" || (ask.stopped && g.state === "error")));
    this.deliver(ask, cx, async (sleep) => {
      const r = await hc(["send", "--json", ...(live ? ["--force"] : []), ask.address, text]);
      if (r.code !== 0) throw new Error(one(r.stderr) || "Could not send the answer");
      const g = await this.settle(ask.address, sleep, taken);
      return g && !taken(g) ? { failed: true } : g;
    });
  }

  deliver(ask, cx, act) {
    cx.spawn(async (cx) => {
      const sleep = (ms) => new Promise((res) => cx.timer.after(ms, () => res()));
      try {
        const g = await act(sleep);
        if (g?.wizard) return;
        if (g?.failed) throw new Error("Not delivered: the agent did not react. Retry sends it again, or answer in the terminal.");
        const rd = await hc(["read", ask.address, "--json"]);
        const declined = rd.code === 0 && declinedOn(JSON.parse(rd.stdout).text ?? "");
        this.set(ask.id, { state: declined ? "stale" : "delivered", ended_at: Date.now(), error: null });
      } catch (e) {
        this.set(ask.id, { state: "failed", error: String(e?.message ?? e) });
      } finally { cx.notify(); }
    });
  }

  retry(ask, cx) {
    // the earlier answer may have landed after we gave up: never send it twice
    const t = liveTerminal(ask.address);
    if (t && ask.sent_turn != null && (t.turn ?? 0) > ask.sent_turn) return this.set(ask.id, { state: "delivered", ended_at: Date.now(), error: null });
    if (ask.chosen?.text) return this.sendText(ask, ask.chosen.text, cx);
    if (ask.chosen) return this.press(ask, ask.chosen, cx);
    this.set(ask.id, { state: "pending", error: null });
  }

  goTo(ask) {
    if (!liveTerminal(ask.address)) return this.set(ask.id, { state: "stale", ended_at: Date.now() });
    if (ask.pane) run("pane.focus", { pane: ask.pane });
    else run("agent.focus", { terminal: ask.address });
  }

  // --- drawing --------------------------------------------------------------

  button(id, label, onClick, strong) {
    const t = theme();
    return div().id(id).px(9).py(2).rounded(6).border(1).border_color(strong ? t.accent : t.border)
      .text_size(12).text_color(t.foreground).cursor_pointer().hover((s) => s.bg(t.raised)).child(label)
      // a double-click must not answer whatever moves under the pointer
      .on_click((e, cx) => { if (!(e?.click_count > 1)) onClick(cx); });
  }

  row(children) { return h_flex().flex_wrap().gap(6).items_center().children(children.filter(Boolean)); }

  option(id, n, label, detail, recommended, onClick) {
    const t = theme();
    return v_flex().id(id).w_full().px(9).py(4).gap(2).rounded(6).border(1).border_color(recommended ? t.accent : t.border)
      .cursor_pointer().hover((s) => s.bg(t.raised)).on_click((e, cx) => { if (!(e?.click_count > 1)) onClick(cx); })
      .child(div().text_color(t.foreground).child(`${n}. ${label}${recommended ? " · recommended" : ""}`))
      .when(Boolean(detail), (el) => el.child(div().text_size(12).text_color(t.dim).child(detail)));
  }

  field() {
    const t = theme();
    return div().border(1).border_color(t.accent).rounded(6).px(8).py(2).child(Input.new(this.input));
  }

  // While an answer waits out its 5 seconds, the card is just this.
  held(id) {
    const t = theme();
    return h_flex().id(`card-${id}`).gap(8).p(8).items_center()
      .child(div().flex_1().min_w(0).text_color(t.muted).child(`Sending: ${lib.oneLine(this.pending.get(id).label)}`))
      .child(this.button(`undo-${id}`, "Undo", (cx) => this.undo(id, cx), true));
  }

  liveCard(ask) {
    const t = theme();
    const id = ask.id;
    if (this.pending.has(id)) return this.held(id);
    const box = v_flex().id(`card-${id}`).gap(6).p(8).rounded(6).border(1)
      .border_color(ask.state === "failed" ? t.blocked : t.border)
      .child(div().text_size(12).text_color(t.dim).child([ask.agent, ask.kind.toLowerCase()].join(" · ")));
    if (ask.folded) {
      return box.child(div().text_color(t.muted).child(lib.oneLine(ask.question)))
        .child(this.row([this.button(`show-${id}`, "Show", () => this.set(id, { folded: false }))]));
    }
    if (ask.context) box.child(div().text_size(12).text_color(t.muted).child(ask.context));
    box.child(div().text_color(t.foreground).child(ask.question || (ask.enriched ? "Needs you in the terminal" : "Reading the dialog…")));
    const sending = ask.state === "sending";
    if (sending) box.child(div().text_size(12).text_color(t.working).child("Sending…"));
    const parts = ask.questions ?? [];
    if (!sending && ask.kind !== "UNCLEAR") {
      box.children(ask.options.map((o, i) => this.option(`opt-${id}-${o.n}`, o.n, o.label, o.detail, ask.recommended === i,
        (cx) => this.choose(ask, o, cx))));
    }
    const drafts = this.drafts[id] ?? {};
    if (!sending && parts.length > 1) {
      parts.forEach((q, i) => {
        const pick = (text) => (cx) => { (this.drafts[id] ??= {})[i] = text; this.box = null; cx.notify(); };
        const part = v_flex().gap(4).child(div().text_size(12).child(`${i + 1}. ${q.text}`));
        if (drafts[i]) part.child(div().text_size(12).text_color(t.accent).child(`→ ${drafts[i]}`));
        part.child(this.row([...q.options.map((o, j) => this.button(`part-${id}-${i}-${j}`, o, pick(o), q.recommended === j)),
          this.button(`type-${id}-${i}`, "Type", (cx) => this.openBox(`${id}#${i}`, "answer", cx))]));
        if (this.box?.id === `${id}#${i}`) part.child(this.field());
        box.child(part);
      });
    }
    const drafted = Object.keys(drafts).length;
    if (this.box?.id === id) box.child(this.field());
    if (ask.state === "failed") box.child(div().text_size(12).text_color(t.blocked).child(ask.error ?? "Failed"));
    const prose = ask.delivery === "send" && !ask.stopped;
    return box.child(this.row([
      ask.state === "failed" && this.button(`retry-${id}`, "Retry", (cx) => this.retry(ask, cx), true),
      !sending && drafted > 0 && this.button(`send-${id}`, `Send answers (${drafted}/${parts.length})`, (cx) => {
        const text = parts.map((q, i) => drafts[i] && `${i + 1}. ${q.text} → ${drafts[i]}`).filter(Boolean).join("\n");
        this.queue(id, `${drafted} answers`, (cx) => this.sendText(ask, text, cx), cx);
      }, true),
      !sending && !ask.wizard && !["UNCLEAR", "APPROVAL", "STOPPED"].includes(ask.kind)
        && this.button(`other-${id}`, ask.options.length ? "Other answer" : "Answer", (cx) => this.openBox(id, "answer", cx)),
      !sending && prose && this.button(`talk-${id}`, "Discuss", (cx) => this.openBox(id, "talk", cx)),
      !sending && this.box?.id === id && this.box.mode === "talk" && this.button(`send-talk-${id}`, "Send", (cx) => this.submit(cx), true),
      this.button(`go-${id}`, "Open session", () => this.goTo(ask)),
      !sending && this.button(`later-${id}`, "Later", () => this.set(id, { folded: true })),
      !sending && this.button(`dismiss-${id}`, "Dismiss", () => this.set(id, { state: "dismissed", ended_at: Date.now() })),
    ]));
  }

  card(q) {
    const t = theme();
    const id = q.key;
    if (this.pending.has(id)) return this.held(id);
    const box = v_flex().id(`card-${id}`).gap(6).p(8).rounded(6).border(1).border_color(t.border);
    const fold = (cx) => { if (!this.open.delete(id)) this.open.add(id); cx.notify(); };
    const head = div().id(`head-${id}`).text_size(12).text_color(t.dim).cursor_pointer().child(lib.where(q)).on_click((_e, cx) => fold(cx));
    if (!this.open.has(id) && !this.errors.has(id) && !this.busy.has(id)) {
      const replied = q.thread.at(-1)?.who === "claude" ? " · replied" : "";
      return box.child(head).child(div().id(`line-${id}`).cursor_pointer().child(lib.oneLine(lib.plain(q.text)) + replied).on_click((_e, cx) => fold(cx)));
    }
    box.child(head).child(div().text_color(t.foreground).child(lib.plain(q.text)));
    for (const m of q.thread) {
      box.child(div().text_size(12).text_color(m.who !== "claude" ? t.muted : t.foreground).child(`${m.who !== "claude" ? "You" : "Claude"}: ${m.text}`));
    }
    const error = this.errors.get(id);
    if (this.busy.has(id)) return box.child(div().text_size(12).text_color(t.working).child("Saving…"));
    if (error) {
      box.child(div().text_size(12).text_color(t.blocked).child(error.msg))
        .child(this.row([this.button(`retry-${id}`, "Retry", (cx) => this.command(id, error.args, cx), true)]));
    }
    const buttons = lib.answers(q);
    if (q.kind === "choose") {
      box.children(buttons.map(([label, text], i) => this.option(`opt-${id}-${i}`, i + 1, label, "", q.recommended === i,
        (cx) => this.save(q, label, text, cx))));
    } else if (buttons.length) {
      box.child(this.row([
        ...buttons.map(([label, text], i) => this.button(`opt-${id}-${i}`, label, (cx) => this.save(q, label, text, cx), true)),
        q.kind === "todo" && this.button(`wrong-${id}`, "Something is wrong", (cx) => this.openBox(id, "wrong", cx)),
      ]));
    }
    if (this.box?.id === id) box.child(this.field());
    if (this.laterFor === id) {
      const put = (when, label) => this.button(`${when}-${id}`, label, (cx) => this.queue(id, `later (${label.toLowerCase()})`,
        (cx) => this.command(id, ["later", id, when], cx), cx));
      box.child(this.row([put("tomorrow", "Tomorrow"), put("week", "Next week")]));
    }
    return box.child(this.row([
      q.kind !== "todo" && this.button(`other-${id}`, q.kind ? "Other answer" : "Answer", (cx) => this.openBox(id, "answer", cx)),
      this.button(`talk-${id}`, "Discuss", (cx) => this.openBox(id, "talk", cx)),
      this.box?.id === id && this.box.mode === "talk" && this.button(`send-talk-${id}`, "Send", (cx) => this.submit(cx), true),
      q.session && this.button(`go-${id}`, "Open session", (cx) => this.command(id, ["continue", q.task], cx)),
      this.button(`later-${id}`, "Later", (cx) => { this.laterFor = this.laterFor === id ? null : id; cx.notify(); }),
    ]));
  }

  render() {
    if (this.isEngine) return div();
    const t = theme();
    const stored = shared(STORED);
    const list = stored?.list ?? [];
    const live = this.live();
    const panel = v_flex().size_full().bg(t.background).text_size(13).text_color(t.foreground);
    panel.child(h_flex().flex_none().w_full().px(10).pt(8).child(div().flex_1())
      .child(this.button("refresh", "Refresh", (cx) => cx.spawn(async (cx) => { await fetchStored(); cx.notify(); }))));
    if (stored?.error) {
      panel.child(div().id("offline").px(10).pt(8).text_size(12).text_color(t.blocked).child(`Can't load recorded questions: ${stored.error}`));
    }
    const body = v_flex().id("list").flex_1().min_h(0).overflow_y_scrollbar().px(8).pb(10).gap(6);
    const title = (text, color) => div().pt(10).text_size(12).font_semibold().text_color(color).child(text);
    if (live.length) body.child(title("Stopped until you answer", t.blocked)).children(live.map((a) => this.liveCard(a)));
    if (list.length) body.child(title("Can wait", t.muted)).children(list.map((q) => this.card(q)));
    if (!live.length && !list.length) body.child(div().pt(10).text_color(t.dim).child(stored ? "No questions waiting." : "Loading…"));
    return panel.child(body);
  }
}
