// The jobs that run by themselves: their list, under the word or button Jobs, and one job at the right or in Details. `gi jobs`
// reads them, Hermes's from its dashboard (the setting `dashboard`) and this Mac's own; order and words are core/view.js's, as on the phone.
import { div } from "gpui-kit";
import { h_flex, v_flex, ScrollHandle } from "gpui-base";
import { home, readTextFile, theme } from "herdr";
import * as lib from "./lib.js";
import { SharedJobs } from "./shared.js";

const AGAIN = 60000; // ms before they are read anew
const BUSY = 3000; // while an update runs: so at the next tick
const NAMES = 90; // the width of a fact's name
const SHOWN = 3; // what ran before, until "Show all"
const SAID = 70; // letters of what came of a review that fit two lines of the list

export class Jobs {
  constructor(view) {
    this.view = view;
    this.got = null; // {server, macs}, as `gi jobs --json` said them last
    this.error = null;
    this.askedAt = 0;
    this.unfolded = new Set(); // the folded parts that were pressed open, and the jobs that show all they ran
    this.scroll = ScrollHandle.new(); // the list's
    this.url = null; // the dashboard's address
    this.said = {}; // a job's id -> [what Hermes answered to the last press, it wasn't done]
    this.sure = null; // [a job's id, the button] that waits for the second yes
    this.busy = null; // the job a press is under way for
    this.edit = null; // {id, was: the time shown when Change was pressed, draft, sure} while a job's time is picked, or {id, back: true}
    this.shared = new SharedJobs(view); // the ones somebody else shared
  }

  read(cx, force = false) {
    this.shared.ensure(this.view.topics.open?.startsWith(lib.JOBS) && this.view.topics.open.slice(lib.JOBS.length), cx);
    if (!force && Date.now() - this.askedAt < (this.got?.news?.state === "busy" ? BUSY : AGAIN)) return;
    this.askedAt = Date.now();
    this.reading = true;
    cx.spawn(async (cx) => {
      try {
        const url = this.url = lib.setting(await readTextFile(`${home()}/${lib.SETTINGS}`).catch(() => null), "dashboard");
        const r = await this.view.gi(["jobs", "--json", ...(url ? ["--server", url] : [])], 45000);
        if (r.code !== 0) throw new Error((r.stderr || r.stdout).trim() || `gi jobs exited ${r.code}`);
        const got = JSON.parse(r.stdout), last = this.got?.server;
        if (got.server?.failed && last) got.server = { ...last, failed: true }; // what Hermes said before stays
        [this.got, this.error] = [got, null];
        if (this.view.word === "jobs") this.shared.look(cx);
      } catch (e) {
        this.error = String(e.message ?? e);
      }
      this.reading = false;
      cx.notify();
    });
  }

  /** Run now, Turn off or on, How often. `gi` asks the dashboard and says what it answered; then the list is read anew.
   *  Run now and Run tonight on a review the front desk starts are `task-session`'s: they are the person's words to it. */
  press(id, what, cx, choice, was) {
    if (this.busy) return;
    [this.busy, this.sure, this.edit, this.said[id]] = [id, null, null, ["Asking…", false]];
    const more = choice ? ["--often", JSON.stringify(choice), "--was", was] : [];
    cx.spawn(async (cx) => {
      try {
        const when = { review: "now", "review-tonight": "tonight", "review-off": "off", "review-on": "on" }[what];
        if (when) {
          const r = await this.view.session(["review-run", id, when], 90000);
          this.said[id] = [lib.plain((r.code === 0 ? r.stdout : r.stderr).trim()), r.code !== 0];
        } else {
          const r = await this.view.gi(["jobs", "--json", ...(this.url ? ["--server", this.url] : []), "--press", id, what, ...more], 45000);
          if (r.code !== 0) throw new Error((r.stderr || r.stdout).trim());
          const got = JSON.parse(r.stdout);
          this.said[id] = [got.said, !got.ok];
        }
      } catch {
        this.said[id] = ["No reply, so it may have been done. Look at the job before you press again.", true];
      }
      this.busy = null;
      this.read(cx, true);
      cx.notify();
    });
    cx.notify();
  }

  /** An opened job's buttons and what the last press was answered with. */
  actions(j) {
    const t = theme(), rules = globalThis.viewRules, [text, bad] = this.said[j.id] ?? [];
    const out = v_flex().w_full().gap(5).px(10).pb(8);
    const row = (...list) => out.child(h_flex().gap(6).flex_wrap().children(list));
    const press = (what, words, onClick, strong) => this.view.button(`job-${what}-${j.id}`, words, onClick, strong);
    const asked = this.sure?.[0] === j.id && j.press.includes(this.sure[1]) && !["pause", "resume"].includes(this.sure[1]) && this.sure[1], sure = asked && rules.jobSure(j, asked);
    if (sure) {
      if (sure.ask) out.child(div().text_size(12).text_color(t.foreground).child(sure.ask));
      row(press("yes", sure.yes, (cx) => this.press(j.id, asked, cx), true), press("no", sure.no, () => (this.sure = null)));
    } else if (rules.jobButtons(j).length) {
      row(...rules.jobButtons(j).map(([what, words]) => press(what, words, (cx) => (rules.jobSure(j, what) ? ((this.sure = [j.id, what]), delete this.said[j.id]) : this.press(j.id, what, cx)))));
    }
    const told = this.said[j.id];
    if (told && !bad && j.doing) told.seen = true;
    if (told?.seen && (!j.doing || j.doing.startsWith("Runs"))) delete this.said[j.id]; // what was answered stays until it runs, or the desk took it off
    const says = this.said[j.id] ? text : j.doing;
    if (says) out.child(div().w_full().min_w(0).text_size(12).text_color(bad ? t.blocked : t.dim).child(says));
    return out;
  }

  /** "What starts it": the clock, Change, on or off, and the picker, with ‹ › for what the phone picks from a list. */
  starts(j) {
    const t = theme(), rules = globalThis.viewRules, starts = rules.jobStarts(j);
    if (!starts) return null;
    const edit = this.edit?.id === j.id ? this.edit : null, editing = !!edit?.draft && starts.change;
    const out = v_flex().w_full().gap(6).px(10).pb(8);
    const text = (words, color = t.foreground) => div().min_w(0).text_size(12).text_color(color).child(words);
    const row = (...list) => out.child(h_flex().w_full().gap(6).flex_wrap().items_center().children(list.filter(Boolean)));
    const button = (key, words, onClick, strong) => this.view.button(`job-${key}-${j.id}`, words, onClick, strong);
    const ask = (next) => () => { [this.edit, this.sure] = [next, null]; delete this.said[j.id]; };
    const send = ([what, choice], was, cx) => this.press(j.id, what, cx, choice, was);
    this.view.topics.head(out, "What starts it");
    if (starts.clock) row(text(starts.clock), starts.change && !editing && button("change", "Change", ask({ id: j.id, was: j.when, draft: rules.jobDraft(j) })));
    const back = starts.back;
    if (back && !editing) {
      if (edit?.back) row(button("back-yes", back.sure, (cx) => send(back.send, j.when, cx), true), button("back-no", "Cancel", ask(null)));
      else row(button("usual", back.words, (cx) => (back.sure ? ask({ id: j.id, back: true })() : send(back.send, j.when, cx))));
    }
    if (starts.press) {
      const [what, words] = starts.press, sure = this.sure?.[0] === j.id && this.sure[1] === what && rules.jobSure(j, what);
      if (sure) {
        row(text(sure.ask));
        row(button("yes", sure.yes, (cx) => this.press(j.id, what, cx), true), button("no", sure.no, () => (this.sure = null)));
      } else row(text(starts.state), button(what, words, (cx) => {
        if (!rules.jobSure(j, what)) return this.press(j.id, what, cx);
        [this.sure, this.edit] = [[j.id, what], null];
        delete this.said[j.id];
      }));
    }
    if (!editing) {
      if (starts.why) row(text(starts.why, t.dim));
      return out;
    }
    const ed = rules.jobEditor(j, edit.draft, edit.sure);
    const set = (draft) => Object.assign(edit, { draft, sure: false });
    row(...ed.kinds.map(([kind, words, on]) => button(`kind-${kind}`, words, () => set(rules.jobPick(j, edit.draft, kind)), on)));
    ed.picks.forEach((p, n) => {
      const at = p.options.findIndex(([value]) => value === p.value);
      const step = (by) => () => set(rules.jobSet(edit.draft, p.key, p.options[(at + by + p.options.length) % p.options.length][0], p.at));
      row(div().w(NAMES).flex_none().text_size(12).text_color(t.dim).child(p.label), button(`less-${n}`, "‹", step(-1)),
        text(p.options[at][1]), button(`more-${n}`, "›", step(1)), p.drop && button(`drop-${n}`, "✕", () => set(rules.jobDropTime(edit.draft, p.at))));
    });
    if (ed.add) row(button("add", "+ a time", () => set(rules.jobAddTime(edit.draft))));
    for (const words of [ed.price, ...ed.notes]) row(text(words, words === ed.price && ed.dear ? t.blocked : t.dim));
    row(ed.save && button("save", ed.save, (cx) => (ed.ask ? (edit.sure = true) : send(rules.jobSend(j, edit.draft), edit.was, cx)), true),
      button("cancel", "Cancel", ask(null)));
    return out;
  }

  /** What the screen says of the job that is asked on: its name, how it stands and its facts. Nothing for another thing. */
  about(name) {
    const rules = globalThis.viewRules, j = name.startsWith(lib.onThing("job", "")) && this.list()?.parts.flatMap((p) => p.rows).find((j) => lib.onThing("job", j.id) === name);
    return j ? [`${j.name}: ${j.doing ?? rules.jobState(j)}`, ...rules.jobFacts(j, Date.now() / 1000).map(([k, said]) => `${k}: ${said}`)].join(" · ") : undefined;
  }

  list() { return this.got && globalThis.viewRules.jobs(this.got, Date.now() / 1000); }

  all() { return this.list()?.parts.flatMap((p) => p.rows) ?? []; }
  find(id) { return this.all().find((j) => j.id === id); }
  named(id) { return this.shared.is(id) ? this.shared.title(id) : (this.find(id)?.name ?? "Job"); }
  /** How many failed: the number on the button and the word. */
  failed() { return this.list()?.parts.find((p) => p.key === "failed")?.rows.length ?? 0; }

  /** The word Jobs: the list, and beside it the job that is open. With details in the main pane only the list is here; in a narrow
   *  window the job takes its place. */
  draw(root) {
    const view = this.view, id = view.topics.open?.startsWith(lib.JOBS) && view.topics.open.slice(lib.JOBS.length);
    const body = h_flex().flex_1().min_h(0);
    const right = () => {
      const out = v_flex().id("job").flex_1().min_w(0).h_full().min_h(0);
      const list = v_flex().id("job-rows").size_full().overflow_y_scrollbar().track_scroll(view.topics.scroll).gap(2).pb(12);
      if (id) this.one(list, id);
      else list.child(div().p(14).text_size(13).text_color(theme().dim).child("Press a job to read it here."));
      return out.child(list);
    };
    if (view.narrow && id && !view.main) return root.child(view.backBar("‹ Jobs", (cx) => view.topics.back(cx))).child(body.child(right()));
    const list = v_flex().id("job-list").size_full().overflow_y_scrollbar().track_scroll(this.scroll).pb(10);
    this.listed(list);
    const column = view.narrow || view.main ? v_flex().id("jobs-left").flex_1().min_w(0) : v_flex().id("jobs-left").w("33%").min_w(280).max_w(480).flex_none();
    body.child(column.h_full().min_h(0).child(list));
    if (!view.narrow && !view.main) body.child(right().border_l(1).border_color(theme().border));
    return root.child(body);
  }

  say(words, color = theme().dim, px = 12) { return div().w_full().min_w(0).px(10).text_size(px).text_color(color).child(words); }

  listed(box) {
    const t = theme(), got = this.list(), now = Date.now() / 1000;
    if (this.error) box.child(this.say(`Can't read the jobs: ${lib.plain(this.error, false)}`, t.blocked).pt(8));
    if (!got) return this.error ? undefined : box.child(this.say("Loading…").pt(8));
    if (!this.error) box.child(this.say(got.head).pt(8)); // else what is below is from before
    for (const why of got.notes) box.child(this.say(why, t.blocked));
    for (const part of got.parts) {
      const folded = part.folded && !part.rows.some((j) => j.shared); // one that was added is never folded away
      const key = `part:${part.key}`, shut = folded && !this.unfolded.has(key);
      if (part.key === "failed") box.child(this.say(part.name, t.blocked, 11.5).pt(10).pb(2).font_semibold());
      else this.view.topics.head(box, part.name);
      if (folded) box.child(h_flex().px(10).py(2).child(this.view.button(`jobs-${part.key}`, shut ? `${part.fold} · show` : "hide", (cx) => this.toggle(key, cx))));
      if (!shut) for (const j of part.rows) box.child(this.row(j, now));
    }
    this.shared.add(box);
  }

  toggle(key, cx) {
    if (!this.unfolded.delete(key)) this.unfolded.add(key);
    cx.notify();
  }

  open(id, cx) {
    delete this.said[id];
    this.sure = this.edit = null;
    this.view.topics.show(lib.JOBS + id, cx, null, true);
  }

  /** A job in the list. A review's second line is what came of it. */
  row(j, now) {
    const t = theme(), rules = globalThis.viewRules, view = this.view;
    const on = (view.main ? view.there?.topic : view.topics.open) === lib.JOBS + j.id;
    const dot = j.status === "off" || j.status === "new" ? "ring" : j.status === "ok" ? "green" : "red";
    const review = j.group === "review", bad = dot === "red";
    const said = j.shared && !bad ? this.shared.line(j) : bad || j.status === "off" || !review ? rules.jobState(j) : j.doing || rules.jobSaid(j) || rules.jobState(j);
    view.placed.push(`job-${j.id}`);
    view.rows += 2;
    const line = div().w_full().min_w(0).text_size(12).text_color(bad ? t.blocked : t.muted);
    const words = v_flex().flex_1().min_w(0)
      .child(div().w_full().truncate().text_size(13).font_semibold().text_color(t.foreground).child(j.name))
      .child(review && !bad ? line.child(lib.clip(said, SAID)) : line.truncate().child(said));
    if (j.asOf && review) words.child(div().w_full().truncate().text_size(11).text_color(t.dim).child(`as of ${j.asOf}`));
    return h_flex().id(`job-${j.id}`).w_full().items_center().gap(8).px(10).py(5).cursor_pointer().bg(on ? t.selected : t.background).hover((s) => s.bg(on ? t.selected : t.raised))
      .child(div().w(lib.COLS.mark).flex_none().child(view.dot(dot))).child(words)
      .child(div().flex_none().text_size(12).text_color(t.dim).child(rules.jobRan(j, now)))
      .on_click((e, cx) => { if (!(e?.click_count > 1)) this.open(j.id, cx); });
  }

  note(note, cx) { this.view.topics.openNote({ vault: this.got.vault, note }, cx); }

  /** One job: what it is for, when, its buttons, what came of it and what ran before, and the box to ask about it. */
  one(box, id) {
    const t = theme(), view = this.view, rules = globalThis.viewRules, now = Date.now() / 1000, j = this.find(id);
    if (this.error) box.child(this.say(`Can't read the jobs: ${lib.plain(this.error, false)}`, t.blocked).pt(8));
    if (id && this.shared.is(id)) return this.shared.page(box, id);
    if (!j) {
      if (this.shared.gone[id]) return box.child(this.say(this.shared.gone[id]).pt(10));
      const words = !id ? "Press a job in the list to read it here." : this.got && !(this.reading && id.includes("global-inbox-shared.")) ? "That job isn't there any more." : this.error ? "" : "Loading…";
      return box.child(this.say(words).pt(10));
    }
    const bad = j.status !== "ok" && j.status !== "off" && j.status !== "new";
    box.child(this.say(j.name, t.foreground, view.big(15)).pt(10).font_semibold());
    if (bad || j.status === "off") box.child(this.say(rules.jobState(j), bad ? t.blocked : t.muted, view.big(13)));
    else if (j.shared && !j.shared.on) box.child(this.say(j.status === "new" ? "Added, and switched off. It hasn't run yet." : "Switched off.", t.muted, view.big(13)));
    if (j.shared?.newer) this.shared.newer(box, j);
    const facts = v_flex().w_full().gap(3).px(10).py(6);
    for (const [name, said] of rules.jobFacts(j, now)) {
      facts.child(h_flex().w_full().items_start().gap(8).text_size(12)
        .child(div().w(NAMES).flex_none().text_color(t.dim).child(name)).child(div().flex_1().min_w(0).text_color(t.foreground).child(said)));
    }
    box.child(facts);
    if (j.link.startsWith("https://")) box.child(h_flex().px(10).pb(6).child(view.button(`open-${j.id}`, "Open the result", (cx) => view.mail.openUrl(lib.openable(j.link), cx))));
    box.child(this.actions(j));
    const starts = this.starts(j);
    if (starts) box.child(starts);
    if (j.shared) this.shared.added(box, j);
    if (j.mine) this.shared.own.button(box, j);
    const newest = j.group === "review" && j.before?.[0];
    if (newest) {
      view.topics.head(box, "What came of it");
      box.child(this.say(rules.jobSaid(j), newest.failed ? t.blocked : t.foreground, view.big(13)));
      if (newest.note && this.got.vault) box.child(h_flex().px(10).py(4).child(view.button(`note-${j.id}`, "Open the note", (cx) => this.note(newest.note, cx))));
    }
    const before = rules.jobBefore(j, now), key = `before:${j.id}`, whole = this.unfolded.has(key);
    if (before.length) view.topics.head(box, "Before");
    for (const [n, b] of (whole ? before : before.slice(0, SHOWN)).entries()) {
      const line = h_flex().id(`ran-${n}`).w_full().items_start().gap(8).px(10).py(2).text_size(12)
        .child(div().w(NAMES).flex_none().text_color(t.dim).child(b.when)).child(div().flex_1().min_w(0).text_color(b.failed ? t.blocked : t.foreground).child(b.words));
      if (b.note && this.got.vault) line.cursor_pointer().hover((s) => s.bg(t.raised)).on_click((e, cx) => { if (!(e?.click_count > 1)) this.note(b.note, cx); });
      box.child(line);
    }
    if (before.length > SHOWN) box.child(h_flex().px(10).py(2).child(view.button(`all-${j.id}`, whole ? "Show fewer" : `Show all ${before.length}`, (cx) => this.toggle(key, cx))));
    view.topics.thingFoot(box, lib.onThing("job", j.id));
  }
}
