// The Tasks panel, and with `view: "projects"` the Projects tab. It only draws;
// `task-session` does the work.
import { View, div } from "gpui-kit";
import { v_flex, h_flex, InputState, Input } from "gpui-base";
import { exec, home, layout, props, run, setShared, terminals, theme, window, readTextFile } from "herdr";
import * as lib from "./lib.js";
import { drawProjects } from "./projects.js";

const stored = (key, fallback) => {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; }
};
const store = (key, value) => localStorage.setItem(key, JSON.stringify(value));
const has = (node, id) => node?.id === id || (node?.children ?? []).some((c) => has(c, id));
const find = (node, id) => (node?.id === id ? node : (node?.children ?? []).map((c) => find(c, id)).find(Boolean));
// our Asks pane, whatever its block is called
const askPane = (node) => node?.content?.mod === "task-asks" ? node : (node?.children ?? []).map(askPane).find(Boolean);

export default class Tasks extends View {
  init(_props, cx) {
    this.projects = props()?.view === "projects";
    this.expanded = new Set(); // Projects rows showing their details
    this.filing = null; // the unmatched session whose Put in… is open
    // the two tabs share storage: each keeps its own list and added lines
    this.keys = this.projects ? { last: "projects", added: "added-projects" } : { last: "last", added: "added" };
    this.choices = stored("choices", {});
    const last = stored(this.keys.last, null);
    this.data = last?.data ?? null;
    this.at = last?.at ?? null;
    this.fresh = false; // this run has fetched successfully and the last fetch did not fail
    this.error = null;
    this.seq = 0;
    this.tried = 0;
    this.open = null; // which dropdown
    this.details = new Set();
    this.busy = new Map(); // id -> verb in progress
    this.closing = new Map(); // id -> the Undo timer
    this.closed = new Set(); // done, until the next refresh drops them
    this.notice = null;
    this.asking = null; // id waiting for a follow-up date
    this.snoozed = stored("snoozed", {}); // id -> { until, title }
    this.snoozing = null; // id choosing how long
    this.showSnoozed = false;
    this.search = InputState.new({ placeholder: "Search all tasks" });
    this.search.on("change", (_e, cx) => cx.notify());
    this.date = InputState.new({ placeholder: "Follow up YYYY-MM-DD" });
    this.date.on("submit", (_e, cx) => this.wait(cx));
    this.box = InputState.new({ placeholder: "Add a task, then Enter" });
    this.box.on("submit", (_e, cx) => this.addTask(cx));
    this.added = stored(this.keys.added, []); // { text, id, at, said, done, bad }, newest first
    this.checkedAt = 0;
    this.stuckSeen = "";
    this.lookedAt = 0;
    cx.timer.every(5000, (cx) => {
      if (!window()?.visible) return;
      if (this.projects && find(layout(), "tasks-panel")?.active !== "projects-tab") return;
      const stuck = [...lib.stuck(terminals())].join();
      if (stuck !== this.stuckSeen) { this.stuckSeen = stuck; cx.notify(); }
      if (Date.now() - this.tried >= 55000) this.refresh(cx);
      else if (this.error) cx.notify(); // the list's age
      if (Date.now() - this.checkedAt >= 10000) this.checkAdded(cx);
    });
    this.refresh(cx);
  }

  async session(args, timeout) {
    return exec(`${home()}/.local/bin/task-session`, args, { timeout });
  }

  refresh(cx) {
    const seq = ++this.seq;
    this.tried = Date.now();
    cx.spawn(async (cx) => {
      let data, error = null;
      try {
        const r = await this.session(this.projects ? ["projects"] : lib.boardArgs(this.choices), 40000);
        if (r.code !== 0) throw new Error(r.stderr.trim() || `exit ${r.code}`);
        data = JSON.parse(r.stdout);
      } catch (e) {
        error = String(e.message ?? e);
      }
      if (seq !== this.seq) return; // a newer fetch is on its way
      this.error = error;
      this.fresh = !error;
      if (data) {
        this.data = data;
        this.at = Date.now();
        this.closed = new Set([...this.closed].filter((id) => this.busy.has(id)));
        store(this.keys.last, { data, at: this.at });
      }
      cx.notify();
    });
  }

  /** The server's address, read once it is there; without it the panel says which setting is missing. */
  async address() {
    const found = lib.dashboard(await readTextFile(`${home()}/${lib.SETTINGS}`).catch(() => null));
    if (!found) throw new Error(lib.NO_SERVER);
    return (this.base = found);
  }

  // fetch has no timeout of its own
  async server(cx, path, options, ms) {
    let timer;
    const late = new Promise((_, no) => { timer = cx.timer.after(ms, () => no(new Error("Hermes did not answer"))); });
    try {
      const r = await Promise.race([fetch((this.base ?? await this.address()) + path, options), late]);
      return { r, j: await Promise.race([r.json(), late]) };
    } finally {
      timer.cancel();
    }
  }

  saveAdded(cx) {
    store(this.keys.added, this.added.filter((a) => a.id)); // a line still being posted has nothing to check later
    cx.notify();
  }

  // Post one line. It is never sent again by itself: after a failure the text goes back in the box.
  addTask(cx) {
    const text = this.box.value().trim();
    if (!text) return;
    const item = { text, at: Date.now(), said: "Saving…" };
    this.added = [item, ...this.added].slice(0, lib.ADDED_SHOWN);
    this.box.set_value("");
    this.saveAdded(cx);
    cx.spawn(async (cx) => {
      let refused = null;
      try {
        const { r, j } = await this.server(cx, "/api/capture", { method: "POST",
          headers: { "Content-Type": "application/json", "X-Dash": "1" }, body: JSON.stringify({ text }) }, 30000);
        if (r.ok && j.id) item.id = j.id;
        else if (r.status === 400 || r.status === 403) refused = `Not saved: ${j.error}`;
      } catch {
        // unreachable or too slow: the post may still have landed
      }
      if (item.id) item.said = lib.SORTING;
      else {
        Object.assign(item, { said: refused ?? lib.MAYBE, done: true, bad: true });
        if (!this.box.value()) this.box.set_value(text);
      }
      this.saveAdded(cx);
    });
  }

  // Ask Hermes what became of the lines still being sorted.
  checkAdded(cx) {
    this.checkedAt = Date.now();
    for (const item of this.added.filter((a) => a.id && !a.done && !a.checking)) {
      item.checking = true;
      cx.spawn(async (cx) => {
        let j = null;
        try {
          const reply = await this.server(cx, `/api/capture?id=${item.id}`, undefined, 20000);
          if (reply.r.ok) j = reply.j;
        } catch {
          // try again next time
        }
        item.checking = false;
        if (j?.sorted) {
          Object.assign(item, { said: `✓ ${j.text}`, done: true });
          this.refresh(cx); // a dated task belongs on the list
        } else if (Date.now() - item.at >= lib.GIVE_UP) {
          Object.assign(item, { said: j ? lib.LATE : "Couldn't check: look in the Todoist Inbox", done: true });
        }
        this.saveAdded(cx);
      });
    }
  }

  choose(key, value, cx) {
    this.choices = { ...this.choices, [key]: value };
    store("choices", this.choices);
    this.open = null;
    if (lib.FILTERS.includes(key)) this.refresh(cx);
    cx.notify();
  }

  clear(cx) {
    this.choices = {};
    store("choices", this.choices);
    this.search.set_value("");
    this.open = null;
    this.refresh(cx);
    cx.notify();
  }

  // One task-session command; its one line (or its refusal) goes to the notice row.
  act(t, verb, args, cx) {
    if (this.busy.has(t.id)) return;
    this.busy.set(t.id, verb);
    this.notice = null;
    cx.notify();
    cx.spawn(async (cx) => {
      let text, bad = false;
      try {
        // start waits for a turn-free main session, pause for the session to write its line
        const r = await this.session(args, 300000);
        bad = r.code !== 0;
        text = (bad ? r.stderr : r.stdout).trim().replace(/^task-session: /, "") || `exit ${r.code}`;
      } catch (e) {
        bad = true;
        text = String(e.message ?? e);
      }
      this.busy.delete(t.id);
      if (bad) this.closed.delete(t.id);
      this.notice = { title: t.title, text, bad };
      this.refresh(cx);
      cx.notify();
    });
  }

  done(t, cx) {
    this.closing.set(t.id, cx.timer.after(4000, (cx) => {
      this.closing.delete(t.id);
      this.closed.add(t.id);
      this.act(t, "Closing…", ["done", t.id], cx);
    }));
    cx.notify();
  }

  undo(t, cx) {
    this.closing.get(t.id)?.cancel();
    this.closing.delete(t.id);
    cx.notify();
  }

  // the card panel counts what needs the owner, so it is told the snoozes (the whole list, the panel owns them)
  tellSnoozes() {
    const until = Object.fromEntries(Object.entries(lib.awake(this.snoozed, Date.now())).map(([id, s]) => [id, s.until]));
    this.session(["snoozes", JSON.stringify(until)], 20000).catch(() => {});
  }

  snooze(task, ms, cx) {
    this.snoozed = { ...lib.awake(this.snoozed, Date.now()), [task.id]: { until: ms ? Date.now() + ms : lib.tomorrow(Date.now()), title: task.title } };
    store("snoozed", this.snoozed);
    this.tellSnoozes();
    this.snoozing = null;
    cx.notify();
  }

  unhide(id, cx) {
    const { [id]: _, ...rest } = this.snoozed;
    this.snoozed = rest;
    store("snoozed", rest);
    this.tellSnoozes();
    cx.notify();
  }

  ask(t, cx) {
    this.asking = t;
    this.date.set_value("");
    this.date.focus();
    cx.notify();
  }

  wait(cx) {
    const t = this.asking;
    const day = this.date.value().trim();
    if (!t || !this.fresh) return;
    if (!/^\d{4}-\d{2}-\d{2}$/.test(day)) {
      this.notice = { title: t.title, text: "type the date as YYYY-MM-DD", bad: true };
      return cx.notify();
    }
    this.asking = null;
    this.date.blur();
    this.act(t, "Saving…", ["waiting", t.id, day], cx);
  }

  todoist(t, cx) {
    cx.spawn(async () => { await exec("open", [`https://app.todoist.com/app/task/${t.id.slice(1)}`]); });
  }

  button(id, label, on, onClick, strong) {
    const t = theme();
    const b = div().id(id).px(9).py(2).rounded(6).border(1).border_color(strong ? t.accent : t.border)
      .text_size(12).child(label);
    if (!on) return b.text_color(t.dim);
    return b.text_color(t.foreground).cursor_pointer().hover((s) => s.bg(t.raised))
      .on_click((_e, cx) => { this.looked(cx); onClick(cx); });
  }

  // A button press means the owner has seen the queue: no Digest tomorrow. Once a minute is plenty.
  looked(cx) {
    if (Date.now() - this.lookedAt < 60000) return;
    this.lookedAt = Date.now();
    cx.spawn(async () => {
      try { await this.session(["looked"], 40000); } catch { this.lookedAt = 0; }
    });
  }

  // Open the questions, all of them or one task's. Neither way goes to the main session.
  openQuestions(task, cx) {
    const root = layout(), pane = askPane(root);
    if (pane) {
      setShared("task-asks.show", { task, at: Date.now() });
      run("layout.select", { stack: "panel-body", child: pane.id });
      return run("layout.show", { id: "panel" });
    }
    if (has(root, "questions-tab")) return run("layout.select", { stack: "tasks-panel", child: "questions-tab" });
    this.notice = { title: "Questions", text: "this layout has no Asks pane; switch layouts, or ask in chat", bad: true };
    cx.notify();
  }

  filters() {
    const t = theme();
    const c = this.choices;
    const pill = ([value, label]) => {
      const on = (c.place ?? "") === value;
      return div().id(`place-${value || "any"}`).px(9).py(2).rounded(99).border(1)
        .border_color(on ? t.accent : t.border).bg(on ? t.selected : t.surface)
        .text_size(12).text_color(on ? t.foreground : t.muted).cursor_pointer()
        .child(label).on_click((_e, cx) => this.choose("place", value, cx));
    };
    const kinds = ["time", ...lib.FILTERS];
    const shown = (kind) => lib.options(kind, this.data?.facets, c[kind]);
    const label = (kind) => shown(kind).find(([v]) => v === (c[kind] ?? ""))?.[1] ?? c[kind];
    // the four that `board` answers need Hermes; time and place are worked out here
    const usable = (kind) => kind === "time" || this.fresh;
    const drop = (kind) => this.button(`drop-${kind}`, `${label(kind)} ▾`, usable(kind), (cx) => {
      this.open = this.open === kind ? null : kind;
      cx.notify();
    }, !!c[kind]);
    const list = this.open && v_flex().border(1).border_color(t.border).rounded(6).bg(t.popover).py(2)
      .children(shown(this.open).map(([value, text]) => div().id(`opt-${this.open}-${value || "any"}`)
        .px(9).py(3).text_size(12).cursor_pointer().hover((s) => s.bg(t.raised))
        .text_color((c[this.open] ?? "") === value ? t.accent : t.foreground).child(text)
        .on_click(((kind) => (_e, cx) => this.choose(kind, value, cx))(this.open))));
    const on = [c.place && lib.PLACES.find(([v]) => v === c.place)?.[1],
      ...kinds.filter((k) => c[k]).map(label)].filter(Boolean);
    return v_flex().gap(6)
      .child(h_flex().flex_wrap().gap(4).children(lib.PLACES.map(pill)))
      .child(h_flex().flex_wrap().gap(4).children(kinds.map(drop)))
      .when(!!list, (el) => el.child(list))
      .when(on.length > 0, (el) => el.child(h_flex().gap(8).text_size(12)
        .child(div().flex_1().min_w(0).text_color(t.muted).child(on.join(" · ")))
        .child(div().id("clear").text_color(t.accent).cursor_pointer().child("Clear")
          .on_click((_e, cx) => this.clear(cx)))));
  }

  // A family request: the sender's words and four buttons, nothing that runs them.
  request(task) {
    const t = theme();
    const id = task.id;
    const busy = this.busy.get(id);
    const card = v_flex().id(`card-${id}`).gap(4).p(8).rounded(6).hover((s) => s.bg(t.surface))
      .child(div().text_color(t.foreground).child(task.title))
      .child(div().text_size(12).text_color(t.dim).child(`From ${task.request}`));
    if (busy) card.child(div().text_size(12).text_color(t.working).child(busy));
    return card.child(h_flex().flex_wrap().gap(6).pt(2).children(lib.REQUEST.map(([action, label]) =>
      this.button(`${action}-${id}`, label, this.fresh && !busy,
        (cx) => this.act(task, "Saving…", ["request", id, action], cx), action === "do-it"))));
  }

  card(task, column, labelled, today, stuck) {
    const t = theme();
    const id = task.id;
    if (this.closing.has(id)) {
      return h_flex().id(`card-${id}`).gap(8).p(8).items_center()
        .child(div().flex_1().min_w(0).text_color(t.muted).child(`Done: ${task.title}`))
        .child(this.button(`undo-${id}`, "Undo", true, (cx) => this.undo(task, cx), true));
    }
    const busy = this.busy.get(id);
    const on = this.fresh && !busy;
    const session = lib.hasSession(task, this.data.in_main, labelled);
    const info = lib.meta(task, today);
    const left = column !== "Doing" && lib.leftOff(task);
    const actions = [
      session
        ? this.button(`go-${id}`, "Go to session", on, (cx) => this.act(task, "Opening…", ["continue", id], cx), true)
        : this.button(`start-${id}`, "Start", on, (cx) => this.act(task, "Sending…", ["start", id], cx), true),
      (column === "Doing" && session || task.actions?.includes("pause")) && this.button(`pause-${id}`, "Pause", on, (cx) => this.act(task, "Pausing…", ["pause", id], cx)),
      task.topics?.includes("doing") && this.button(`off-${id}`, "Not on it", on, (cx) => this.act(task, "Saving…", ["doing", id, "--off"], cx)),
      this.button(`done-${id}`, "Done", on, (cx) => this.done(task, cx)),
      this.button(`snooze-${id}`, "Snooze", true, (cx) => {
        this.snoozing = this.snoozing === id ? null : id;
        cx.notify();
      }),
      this.button(`more-${id}`, this.details.has(id) ? "Hide details" : "Details", true, (cx) => {
        if (!this.details.delete(id)) this.details.add(id);
        cx.notify();
      }),
    ].filter(Boolean);
    const card = v_flex().id(`card-${id}`).gap(4).p(8).rounded(6).hover((s) => s.bg(t.surface))
      .child(div().text_color(t.foreground).child(task.title))
      .child(div().text_size(12).text_color(info.late ? t.blocked : t.dim).child(info.text));
    if (left) card.child(div().text_size(12).text_color(t.muted).child(`Left off: ${left}`));
    if (stuck.has(id)) card.child(div().text_size(12).text_color(t.blocked).child("Waiting on you"));
    if (task.questions) {
      card.child(div().id(`asks-${id}`).text_size(12).text_color(t.blocked).cursor_pointer().hover((s) => s.text_color(t.accent))
        .child(`Questions: ${task.questions} ›`)
        .on_click((_e, cx) => { this.looked(cx); this.openQuestions(id, cx); }));
    }
    if (busy) card.child(div().text_size(12).text_color(t.working).child(busy));
    card.child(h_flex().flex_wrap().gap(6).pt(2).children(actions));
    if (this.snoozing === id) {
      card.child(h_flex().flex_wrap().gap(6).items_center()
        .child(div().text_size(12).text_color(t.muted).child("Hide for"))
        .children(lib.SNOOZES.map(([key, label, ms]) =>
          this.button(`hide-${id}-${key}`, label, true, (cx) => this.snooze(task, ms, cx)))));
    }
    return this.details.has(id) ? card.child(this.more(task, column, on)) : card;
  }

  more(task, column, on) {
    const t = theme();
    const id = task.id;
    const note = task.note ? `Note: ${task.note}` : task.folder ? `Project notes: ${task.folder}` : null;
    const actions = [
      column !== "Doing" && !task.due && !task.recurring && task.source === "todoist"
        && this.button(`later-${id}`, "Not now", on, (cx) => this.act(task, "Moving…", ["not-now", id], cx)),
      this.button(`alone-${id}`, "Run unattended", on, (cx) => this.act(task, "Starting…", ["unattended", id], cx)),
      !task.recurring && this.button(`wait-${id}`, "Waiting on someone", on, (cx) => this.ask(task, cx)),
      this.button(`todoist-${id}`, "Open in Todoist", this.fresh, (cx) => this.todoist(task, cx)),
    ].filter(Boolean);
    const box = v_flex().gap(6).pt(6).border_t(1).border_color(t.border).text_size(12).text_color(t.muted)
      .child(div().child(task.description?.trim() || "No description."));
    if (note) box.child(div().child(note));
    if (this.asking?.id === id) {
      box.child(h_flex().gap(6).items_center()
        .child(div().flex_1().min_w(0).border(1).border_color(t.input).rounded(6).px(6).child(Input.new(this.date)))
        .child(this.button(`save-${id}`, "Save", on, (cx) => this.wait(cx), true)));
    }
    return box.child(h_flex().flex_wrap().gap(6).children(actions));
  }

  // Where the list goes when there has never been one.
  unloaded() {
    const t = theme();
    const box = v_flex().gap(8).p(10);
    if (!this.error) return box.child(div().text_color(t.dim).child("Loading…"));
    return box.child(div().text_color(t.blocked).font_semibold().child(`Couldn't load your ${this.projects ? "projects" : "tasks"}`))
      .child(div().text_size(12).text_color(t.muted).child(this.error.slice(0, 300)))
      .child(div().text_size(12).child(lib.loadHint(this.error)))
      .child(h_flex().child(this.button("retry", "Retry", true, (cx) => this.refresh(cx), true)));
  }

  render() {
    const t = theme();
    const panel = v_flex().size_full().bg(t.background).text_size(13).text_color(t.foreground);
    const head = v_flex().gap(8).p(10);
    head.child(h_flex().gap(8).items_center().child(div().flex_1().min_w(0).border(1).border_color(t.input).rounded(6).px(8).py(2).child(Input.new(this.box)))
      .child(this.button("refresh", "Refresh", true, (cx) => this.refresh(cx))));
    for (const a of this.added) {
      head.child(v_flex().text_size(12)
        .child(div().text_color(t.foreground).child(a.text))
        .child(div().text_color(a.bad ? t.blocked : t.muted).child(a.said)));
    }
    if (this.notice) {
      head.child(div().id("notice").text_size(12).cursor_pointer()
        .text_color(this.notice.bad ? t.blocked : t.muted).child(`${this.notice.title}: ${this.notice.text}`)
        .on_click((_e, cx) => { this.notice = null; cx.notify(); }));
    }
    if (this.error && this.data) {
      const old = `This list is ${lib.age(Date.now() - this.at)} old.`;
      head.child(div().id("offline").text_size(12).text_color(t.blocked).child(`Can't reach Hermes. ${old}`))
        .child(div().text_size(11).text_color(t.dim).child(this.error.slice(0, 200)));
    }
    if (this.projects) return this.data ? drawProjects(this, panel, head) : panel.child(head).child(this.unloaded());
    const open = this.data?.questions_total;
    if (open) {
      head.child(h_flex().child(this.button("questions", `Questions: ${open}`, true, (cx) => this.openQuestions(null, cx), true)));
    }
    head.child(div().border(1).border_color(t.input).rounded(6).px(8).py(2).child(Input.new(this.search)))
      .child(this.filters());
    if (!this.data) return panel.child(head).child(this.unloaded());

    const today = lib.localDay();
    const labelled = new Set(terminals().filter((x) => x.state === "live").map((x) => x.labels?.todoist).filter(Boolean));
    const stuck = lib.stuck(terminals());
    const search = this.search.value().trim();
    const asleep = lib.awake(this.snoozed, Date.now());
    const hidden = new Set([...this.closed, ...Object.keys(asleep)]);
    const { groups, backlog } = lib.view(this.data, this.choices, search, today, hidden);
    const list = v_flex().id("list").flex_1().min_h(0).overflow_y_scrollbar().px(6).pb(10).gap(2);
    const count = Object.keys(asleep).length;
    if (count) {
      head.child(h_flex().gap(8).text_size(12)
        .child(div().flex_1().text_color(t.muted).child(`${count} snoozed`))
        .child(div().id("snoozed").text_color(t.accent).cursor_pointer().child(this.showSnoozed ? "Hide" : "Show")
          .on_click((_e, cx) => { this.showSnoozed = !this.showSnoozed; cx.notify(); })));
    }
    if (count && this.showSnoozed) {
      for (const [id, s] of Object.entries(asleep)) {
        list.child(h_flex().gap(8).px(8).pt(6).items_center()
          .child(div().flex_1().min_w(0).text_size(12)
            .child(div().child(s.title))
            .child(div().text_color(t.dim).child(lib.timeLeft(s.until - Date.now()))))
          .child(this.button(`unhide-${id}`, "Unhide", true, (cx) => this.unhide(id, cx))));
      }
    }
    for (const g of groups) {
      list.child(div().px(8).pt(10).text_size(12).font_semibold().text_color(t.muted).child(g.name));
      for (const task of g.tasks) {
        list.child(g.name === "From the family" ? this.request(task) : this.card(task, g.name, labelled, today, stuck));
      }
      if (g.more) list.child(div().px(8).text_size(12).text_color(t.dim).child(`${g.more} more. Search or filter to find them.`));
    }
    if (!groups.length) list.child(div().px(8).pt(10).text_color(t.dim).child("No matching tasks."));
    if (!search && !lib.FILTERS.some((k) => this.choices[k])) {
      list.child(div().px(8).pt(10).text_size(12).text_color(t.dim).child(`${backlog} in the backlog. Search to find them.`));
    }
    return panel.child(head).child(list);
  }
}
