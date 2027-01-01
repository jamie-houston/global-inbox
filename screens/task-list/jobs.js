// The jobs that run by themselves: a line at the foot of Projects, and their page, at the right or in Details. `gi jobs`
// reads them, Hermes's from its dashboard (the setting `dashboard`) and this Mac's own; order and words are core/view.js's, as on the phone.
import { div } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { home, readTextFile, theme } from "herdr";
import * as lib from "./lib.js";

const AGAIN = 60000; // ms before they are read anew
const NAMES = 90; // the width of a fact's name

export class Jobs {
  constructor(view) {
    this.view = view;
    this.got = null; // {server, macs}, as `gi jobs --json` said them last
    this.error = null;
    this.askedAt = 0;
    this.unfolded = new Set(); // the parts and jobs that were pressed open
    this.url = null; // the dashboard's address
    this.said = {}; // a job's id -> [what Hermes answered to the last press, it wasn't done]
    this.sure = null; // the job whose Pause waits for the second yes
    this.busy = null; // the job a press is under way for
  }

  read(cx, force = false) {
    if (!force && Date.now() - this.askedAt < AGAIN) return;
    this.askedAt = Date.now();
    cx.spawn(async (cx) => {
      try {
        const url = this.url = lib.setting(await readTextFile(`${home()}/${lib.SETTINGS}`).catch(() => null), "dashboard");
        const r = await this.view.gi(["jobs", "--json", ...(url ? ["--server", url] : [])], 45000);
        if (r.code !== 0) throw new Error((r.stderr || r.stdout).trim() || `gi jobs exited ${r.code}`);
        const got = JSON.parse(r.stdout), last = this.got?.server;
        if (got.server?.failed && last) got.server = { ...last, failed: true }; // what Hermes said before stays
        [this.got, this.error] = [got, null];
      } catch (e) {
        this.error = String(e.message ?? e);
      }
      cx.notify();
    });
  }

  /** Run now, Pause or Turn on again. `gi` asks the dashboard and says what it answered; then the list is read anew. */
  press(id, what, cx) {
    if (this.busy) return;
    [this.busy, this.sure, this.said[id]] = [id, null, ["Asking…", false]];
    cx.spawn(async (cx) => {
      try {
        const r = await this.view.gi(["jobs", "--json", ...(this.url ? ["--server", this.url] : []), "--press", id, what], 45000);
        if (r.code !== 0) throw new Error((r.stderr || r.stdout).trim());
        const got = JSON.parse(r.stdout);
        this.said[id] = [got.said, !got.ok];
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
    const out = v_flex().w_full().gap(5).px(10).pb(8).pl(10 + lib.COLS.mark + 8);
    const row = (...list) => out.child(h_flex().gap(6).flex_wrap().children(list));
    const press = (what, words, onClick, strong) => this.view.button(`job-${what}-${j.id}`, words, onClick, strong);
    if (this.sure === j.id && j.press.includes("pause")) {
      out.child(div().text_size(12).text_color(t.foreground).child(rules.JOB_SURE.ask));
      row(press("yes", rules.JOB_SURE.yes, (cx) => this.press(j.id, "pause", cx), true), press("no", rules.JOB_SURE.no, () => (this.sure = null)));
    } else if (rules.jobButtons(j).length) {
      row(...rules.jobButtons(j).map(([what, words]) => press(what, words, (cx) => (what === "pause" ? ((this.sure = j.id), delete this.said[j.id]) : this.press(j.id, what, cx)))));
    }
    if (text) out.child(div().w_full().min_w(0).text_size(12).text_color(bad ? t.blocked : t.dim).child(text));
    return out;
  }

  /** The jobs that are pressed open, by id. */
  opened() { return [...this.unfolded].filter((k) => k.startsWith("job:")).map((k) => k.slice(4)); }

  /** What the screen says of the job that is asked on: its name, how it stands and its facts. Nothing for another thing. */
  about(name) {
    const rules = globalThis.viewRules, j = name.startsWith(lib.onThing("job", "")) && this.list()?.parts.flatMap((p) => p.rows).find((j) => lib.onThing("job", j.id) === name);
    return j ? [`${j.name}: ${rules.jobState(j)}`, ...rules.jobFacts(j, Date.now() / 1000).map(([k, said]) => `${k}: ${said}`)].join(" · ") : undefined;
  }

  list() { return this.got && globalThis.viewRules.jobs(this.got, Date.now() / 1000); }

  asks(j) {
    const box = v_flex().w_full().pb(8).pl(lib.COLS.mark + 8);
    this.view.topics.thingFoot(box, lib.onThing("job", j.id));
    return box;
  }

  /** The foot of the left side. */
  line(box, picked) {
    const got = this.list();
    if (!this.error && (!got || got.line === "none")) return;
    this.view.topics.head(box, "Runs by itself");
    box.child(this.view.topics.row("project-jobs", picked, this.error || got.bad ? "red" : "", "Jobs", "", this.error ? "can't be read" : got.line, (cx) => this.view.topics.show(lib.JOBS, cx, null)));
  }

  page(box) {
    const t = theme(), got = this.list(), now = Date.now() / 1000;
    const say = (words, color = t.dim, px = 12) => div().w_full().min_w(0).px(10).text_size(px).text_color(color).child(words);
    box.child(say("Jobs", t.foreground, 17).pt(10).font_semibold());
    if (this.error) box.child(say(`Can't read the jobs: ${lib.plain(this.error, false)}`, t.blocked));
    if (!got) return this.error ? undefined : box.child(say("Loading…"));
    if (!this.error) box.child(say(got.head)); // else what is below is from before
    for (const why of got.notes) box.child(say(why, t.blocked));
    for (const part of got.parts) {
      const key = `part:${part.key}`, shut = part.folded && !this.unfolded.has(key);
      this.view.topics.head(box, part.name);
      if (part.folded) box.child(h_flex().px(10).py(2).child(this.view.button(`jobs-${part.key}`, shut ? `${part.fold} · show` : "hide", (cx) => this.toggle(key, cx))));
      if (!shut) for (const j of part.rows) box.child(this.row(j, now));
    }
  }

  toggle(key, cx) {
    const id = key.startsWith("job:") ? key.slice(4) : null;
    if (id) delete this.said[id];
    if (this.sure === id) this.sure = null;
    if (!this.unfolded.delete(key)) this.unfolded.add(key);
    if (this.view.data) this.view.makeBoxes(); // its Ask: never made while drawing
    cx.notify();
  }

  row(j, now) {
    const t = theme(), rules = globalThis.viewRules, key = `job:${j.id}`, open = this.unfolded.has(key);
    const dot = j.status === "off" || j.status === "new" ? "ring" : j.status === "ok" ? "green" : "red";
    const words = v_flex().flex_1().min_w(0)
      .child(div().w_full().truncate().text_size(13).font_semibold().text_color(t.foreground).child(j.name))
      .child(div().w_full().truncate().text_size(12).text_color(t.muted).child(rules.jobState(j)));
    const head = h_flex().id(key).w_full().items_center().gap(8).px(10).py(5).cursor_pointer().hover((s) => s.bg(t.raised))
      .child(div().w(lib.COLS.mark).flex_none().child(this.view.dot(dot))).child(words)
      .child(div().flex_none().text_size(12).text_color(t.dim).child(rules.jobRan(j, now)))
      .on_click((e, cx) => { if (!(e?.click_count > 1)) this.toggle(key, cx); });
    if (!open) return head;
    const facts = v_flex().w_full().gap(3).px(10).pb(8).pl(10 + lib.COLS.mark + 8);
    for (const [name, said] of rules.jobFacts(j, now)) {
      facts.child(h_flex().w_full().items_start().gap(8).text_size(12)
        .child(div().w(NAMES).flex_none().text_color(t.dim).child(name)).child(div().flex_1().min_w(0).text_color(t.foreground).child(said)));
    }
    if (j.link.startsWith("https://")) facts.child(h_flex().child(this.view.button(`open-${j.id}`, "Open the result", (cx) => this.view.mail.openUrl(lib.openable(j.link), cx))));
    return v_flex().w_full().bg(t.surface).child(head).child(facts).child(this.actions(j)).child(this.asks(j));
  }
}
