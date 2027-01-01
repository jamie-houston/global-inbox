// Jobs that somebody else shared (`gi shared`): what the places of the setting `shared` have, all of one job before it is added, and
// of an added one its switch and its new version. Everything a repo says is shown as plain words: nothing of it is opened or rendered.
import { div } from "gpui-kit";
import { h_flex, v_flex, Input } from "gpui-base";
import { theme } from "herdr";
import * as lib from "./lib.js";
import { OwnJob } from "./own-job.js";

const SHELF = "+shared"; // after `lib.JOBS`: what the places have; with "/PLACE/NAME" after it, one job before it is added
const ADDED = "mac-com.global-inbox-shared."; // a job's id in the list of jobs, before its name
const LONG = 150000; // ms: a repo is fetched first
const NAMES = 90; // the width of a fact's name
const SIGNS = { "+": "+ ", "-": "− ", " ": "  " };

export class SharedJobs {
  constructor(view) {
    this.view = view;
    this.data = {}; // a page's id (or "new:NAME") -> what `gi` answered for it
    this.loading = new Set();
    this.said = {}; // a page's id -> [words, it wasn't done]
    this.busy = null; // the page a press is under way for
    this.taking = null; // the job whose taking off waits for the second yes
    this.gone = {}; // the id of a job that was taken off -> what was answered
    this.own = new OwnJob(this); // sharing one of yours
    this.lookedAt = 0;
    this.pressedAt = 0; // a list of jobs asked for before this doesn't know what the press did
  }

  is(id) { return this.own.is(id) || id === SHELF || id.startsWith(`${SHELF}/`); }
  title(id) { return this.own.is(id) ? this.own.title(id) : id === SHELF ? "Shared jobs" : (this.data[id]?.name ?? id.split("/").pop()); }

  /** `gi shared …`: what it answered, as {ok, said, …}. */
  async gi(args) {
    const r = await this.view.gi(["shared", ...args, "--json"], LONG);
    try {
      return JSON.parse(r.stdout);
    } catch {
      return { ok: false, said: (r.stderr || r.stdout).trim().split("\n").pop() || "No reply. Look before you press again." };
    }
  }

  /** What a page needs is here: kept, and the boxes it asks in are made (never while drawing). */
  took(key, got) {
    this.data[key] = got;
    if (this.own.is(key)) this.own.took(got);
    for (const [name, ask] of Object.entries(got.asks ?? {})) this.view.box(`ask:${key}:${name}`, ask.gets === "words" ? "Your words" : "A folder, as ~/…");
  }

  /** Read what the open page needs and doesn't have yet. */
  ensure(id, cx) {
    if (!id) return;
    const j = !this.is(id) && this.view.jobs.find(id);
    const key = this.is(id) ? id : j?.shared?.newer ? `new:${j.shared.name}` : null;
    if (!key || key in this.data || this.loading.has(key)) return;
    this.loading.add(key);
    cx.spawn(async (cx) => {
      const args = this.own.is(id) ? this.own.args(id) : j ? ["changes", j.shared.name] : id === SHELF ? ["list"] : ["show", id.slice(SHELF.length + 1)];
      const got = await this.gi(args).catch((e) => ({ ok: false, said: String(e.message ?? e) }));
      this.loading.delete(key);
      this.took(key, got);
      cx.notify();
    });
  }

  /** A page was opened: it is read anew. */
  opened(id, cx) {
    const key = this.is(id) ? id : `new:${id.slice(ADDED.length)}`;
    delete this.data[key];
    delete this.said[id];
    this.taking = null;
    this.ensure(id, cx);
  }

  /** Jobs is on the screen: ask for newer versions. `gi` does it once a day at most. */
  look(cx) {
    if (!this.view.jobs.got?.shared || Date.now() - this.lookedAt < 3600000) return;
    this.lookedAt = Date.now();
    cx.spawn(async (cx) => {
      await this.gi(["look"]).catch(() => null);
      this.view.jobs.read(cx, true);
      cx.notify();
    });
  }

  /** One `gi shared` press for the page `id`; `then` when it was done. */
  press(id, args, cx, then) {
    if (this.busy) return;
    [this.busy, this.taking, this.said[id]] = [id, null, ["Working…", false]];
    cx.spawn(async (cx) => {
      const got = await this.gi(args).catch(() => ({ ok: false, said: "No reply, so it may have been done. Look before you press again." }));
      this.busy = null;
      this.pressedAt = Date.now();
      if (/look again/.test(got.said)) for (const key of [id, `new:${args[1]}`]) delete this.data[key]; // what is shown is old
      this.said[id] = [got.said, !got.ok];
      if (got.ok) then?.(got, cx);
      this.view.jobs.read(cx, true);
      cx.notify();
    });
    cx.notify();
  }

  answers(key, asks) {
    return Object.keys(asks).flatMap((name) => ["--answer", `${name}=${this.view.inputs.get(`ask:${key}:${name}`)?.value().trim() ?? ""}`]);
  }

  // --- drawing ---

  say(words, color = theme().dim, px = 12) { return div().w_full().min_w(0).px(10).py(1).text_size(px).text_color(color).child(words); }
  head(box, words) { this.view.topics.head(box, words); }
  buttons(box, ...list) { box.child(h_flex().w_full().px(10).py(6).gap(6).flex_wrap().items_center().children(list)); }
  answered(box, id) {
    const [words, bad] = this.said[id] ?? [];
    if (words) box.child(this.say(words, bad ? theme().blocked : theme().dim));
  }

  facts(box, list) {
    const t = theme(), out = v_flex().w_full().gap(3).px(10).py(4);
    for (const [name, words] of list) {
      this.view.placed.push(words);
      out.child(h_flex().w_full().items_start().gap(8).text_size(12)
        .child(div().w(NAMES).flex_none().text_color(t.dim).child(name)).child(div().flex_1().min_w(0).text_color(t.foreground).child(words)));
    }
    box.child(out);
  }

  reaches(box, rows, what = "it") {
    this.head(box, `What ${what} can reach. macOS holds it to this`);
    this.facts(box, rows);
  }

  asks(box, key, asks) {
    const t = theme(), names = Object.entries(asks);
    if (!names.length) return;
    this.head(box, "It asks you");
    for (const [name, ask] of names) {
      box.child(this.say(`${ask.ask}${ask.gets === "write" ? " (it reads and writes there)" : ask.gets === "read" ? " (it reads there)" : ""}`, t.foreground));
      const input = this.view.inputs.get(`ask:${key}:${name}`);
      if (input) box.child(h_flex().px(10).py(2).child(div().w_full().max_w(420).border(1).border_color(t.border).rounded(6).px(8).py(2).child(Input.new(input))));
    }
  }

  code(words, color = theme().foreground) {
    return div().w_full().min_w(0).px(8).py(4).rounded(6).bg(theme().raised).text_size(11.5).font_family("Menlo").text_color(color).child(words);
  }

  /** The open page of what the places have, or of one job there. */
  page(box, id) {
    if (this.own.is(id)) return this.own.page(box, id);
    const got = this.data[id];
    if (!got) return box.child(this.say(id === SHELF ? "Reading the places in your settings…" : "Reading it…").pt(10));
    if (!got.ok) {
      box.child(this.say(got.said, theme().blocked).pt(10));
      return id === SHELF ? undefined : this.buttons(box, this.view.button("shared-back", "Shared jobs", (cx) => this.view.jobs.open(SHELF, cx)));
    }
    return id === SHELF ? this.shelf(box, got) : this.before(box, id, got);
  }

  shelf(box, got) {
    const t = theme(), view = this.view;
    box.child(this.say("Shared jobs", t.foreground, view.big(15)).pt(10).font_semibold());
    box.child(this.say(`Read just now from ${got.places.length === 1 ? "1 place" : `${got.places.length} places`} in your settings.`));
    for (const place of got.places) {
      this.head(box, place.place);
      if (place.error) box.child(this.say(`Not read now: ${place.error}`, t.blocked));
      else if (!place.jobs.length) box.child(this.say("Nothing in it yet."));
      for (const j of place.jobs) {
        const name = j.id.split("/").pop(), here = view.jobs.find(ADDED + name);
        const words = j.refused ? `Can't be added: ${j.refused}` : `${j.what} ${j.by}.`;
        view.placed.push(`${j.id} ${words}`);
        const line = h_flex().id(`shared-${j.id}`).w_full().items_start().gap(8).px(10).py(5)
          .child(v_flex().flex_1().min_w(0)
            .child(div().w_full().min_w(0).text_size(13).font_semibold().text_color(j.refused ? t.muted : t.foreground).child(j.name))
            .child(div().w_full().min_w(0).text_size(12).text_color(t.muted).child(words)))
          .child(div().flex_none().max_w(140).truncate().text_size(12).text_color(t.dim).child(here ? "on this Mac" : j.costs));
        if (!j.refused) line.cursor_pointer().hover((s) => s.bg(t.raised)).on_click((e, cx) => { if (!(e?.click_count > 1)) view.jobs.open(`${SHELF}/${j.id}`, cx); });
        box.child(line);
      }
    }
  }

  /** All of one job, before it is added: nothing of it has run. */
  before(box, id, job) {
    const t = theme(), view = this.view, ident = job.id, name = ident.split("/").pop(), place = ident.split("/")[0];
    const here = view.jobs.find(ADDED + name), files = Object.entries(job.files);
    const count = files.map(([, text]) => text.replace(/\n$/, "").split("\n").length), total = count.reduce((a, b) => a + b, 0);
    box.child(this.say(job.name, t.foreground, view.big(15)).pt(10).font_semibold());
    box.child(this.say(here ? "A job of this name is on this Mac already." : "Not on this Mac yet. Nothing has run."));
    this.facts(box, [["What for", job.what], ["You get", job.result], ["Runs", `${job.when}, by itself, once you switch it on`], ["Costs", job.costs || "not said"],
      ["From", `${job.by}, in ${place}. Last changed ${job.changed}`], ["Needs", job.needs.join(", ") || "nothing"]]);
    this.reaches(box, job.reaches);
    if (!here) this.asks(box, id, job.asks);
    this.head(box, `All of it: ${files.length} files, ${total} lines`);
    for (const [n, [path, text]] of files.entries()) {
      const key = `file:${id}:${path}`, open = (path === job.run) !== view.jobs.unfolded.has(key);
      box.child(h_flex().px(10).py(2).child(view.button(`file-${n}`, `${open ? "▾" : "▸"} ${path} · ${count[n]} lines`, (cx) => view.jobs.toggle(key, cx))));
      if (open) box.child(div().w_full().px(10).py(2).child(this.code(text.replace(/\n$/, "").replaceAll("\t", "    "))));
    }
    box.child(div().w_full().px(10).py(6).child(div().w_full().min_w(0).px(10).py(8).rounded(8).border(1).border_color(t.accent).text_size(12).text_color(t.foreground)
      .child(`This is somebody else's program, and it will run by itself on your Mac. No check can prove that it is safe. Read it, or ask ${job.by}.`)));
    const no = view.button("shared-no", here ? "Back" : "No", (cx) => view.jobs.open(SHELF, cx));
    const read = view.button("shared-read", "Let Claude read it with me", (cx) => this.press(id, ["read", ident, "--commit", job.commit], cx));
    const add = here
      ? view.button("shared-here", "Open the one on this Mac", (cx) => view.jobs.open(ADDED + name, cx), true)
      : view.button("shared-add", "Add, switched off", (cx) => this.press(id, ["add", ident, "--commit", job.commit, ...this.answers(id, job.asks)], cx,
        (_, cx) => { delete this.said[id]; view.jobs.open(ADDED + name, cx); }), true);
    if (this.busy !== id) this.buttons(box, add, read, no);
    this.answered(box, id);
  }

  /** The newer version of an added job: what it changes, and what it reaches that yours doesn't. */
  newer(box, j) {
    const t = theme(), view = this.view, key = `new:${j.shared.name}`, got = this.data[key];
    if (got?.same) return;
    this.head(box, "A new version is there");
    box.child(this.say("Yours stays as it is until you take this one.", t.foreground));
    if (!got) return box.child(this.say("Reading it…"));
    if (!got.ok) return box.child(this.say(got.said, t.blocked));
    box.child(this.say(`Changed ${got.changed}`));
    for (const why of got.more) {
      view.placed.push(why);
      box.child(this.say(why, t.blocked));
    }
    if (!got.more.length) box.child(this.say("It reaches nothing new."));
    for (const f of got.files) {
      box.child(this.say(f.file, t.muted).pt(6));
      const runs = []; // lines of one sign, together
      for (const [sign, text] of f.lines) {
        if (runs.at(-1)?.[0] === sign) runs.at(-1)[1].push(text);
        else runs.push([sign, [text]]);
      }
      const diff = v_flex().w_full().px(10).gap(1);
      for (const [sign, lines] of runs) {
        const words = sign === "@" ? "…" : lines.map((l) => SIGNS[sign] + l.replaceAll("\t", "    ")).join("\n");
        view.placed.push(words);
        diff.child(this.code(words, sign === "-" ? t.dim : sign === "+" ? t.foreground : t.muted));
      }
      box.child(diff);
    }
    if (got.more.length) this.reaches(box, got.reaches, "the new version");
    this.asks(box, key, got.asks);
    if (this.busy !== j.id) {
      this.buttons(box,
        view.button("shared-take", "Take the new version", (cx) => this.press(j.id, ["update", j.shared.name, "--commit", got.commit, ...this.answers(key, got.asks)], cx, () => delete this.data[key]), true),
        view.button("shared-leave", "Leave mine", (cx) => this.press(j.id, ["leave", j.shared.name], cx, () => delete this.data[key])));
    }
  }

  /** What an added job's page has beyond another job's: where it is from, what it reaches, its switch and taking it off. */
  added(box, j) {
    const t = theme(), view = this.view, s = j.shared;
    this.facts(box, [["From", `${s.by}, in ${s.place}`], ["Costs", s.costs || "not said"]]);
    this.reaches(box, s.reaches);
    if (this.busy === j.id) return this.answered(box, j.id);
    if (this.taking === s.name) {
      box.child(this.say("Take it off? Its program goes to the Trash. What it made stays.", t.foreground).pt(6));
      this.buttons(box,
        view.button("shared-yes", "Yes, take it off", (cx) => this.press(j.id, ["remove", s.name], cx, (got) => (this.gone[j.id] = got.said)), true),
        view.button("shared-keep", "Keep it", () => (this.taking = null)));
    } else {
      this.buttons(box,
        view.button("shared-switch", s.on ? "Switch off" : `Switch on · ${s.when}`, (cx) => this.press(j.id, [s.on ? "off" : "on", s.name], cx)),
        view.button("shared-off", "Take it off this Mac", () => { this.taking = s.name; delete this.said[j.id]; }));
    }
    this.answered(box, j.id);
  }

  /** The second line of an added job in the list. */
  line(j) { return [`From ${j.shared.by}`, j.shared.newer ? "a new version is there" : !j.shared.on && "switched off"].filter(Boolean).join(" · "); }

  /** Under the list: the way to add one. Only with the setting `shared`. */
  add(box) {
    if (!this.view.jobs.got?.shared) return;
    box.child(h_flex().px(10).pt(12).child(this.view.button("shared-add-open", "+ Add a shared job", (cx) => this.view.jobs.open(SHELF, cx), true)));
  }
}
