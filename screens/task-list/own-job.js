// Share a job of your own (`gi shared mine`): where to, every line that goes, what stops it, and the press that sends it. The folder is
// made by a session in a copy. Nothing is sent before "Send".
import { div } from "gpui-kit";
import { h_flex, Input } from "gpui-base";
import { theme } from "herdr";
import * as lib from "./lib.js";

const SHARE = "+share/"; // after `lib.JOBS`: with the label of one of your jobs after it, the page that shares it
const ASKED = { employer: "Your employer's name", name: "Your own name" };

export class OwnJob {
  constructor(shared) {
    this.shared = shared;
    this.view = shared.view;
    this.to = {}; // a page's id -> the place that was picked
    this.link = {}; // a page's id -> the pull request
  }

  is(id) { return id.startsWith(SHARE); }
  title(id) { return `Share: ${this.shared.data[id]?.name ?? "a job of yours"}`; }
  args(id) { return ["mine", id.slice(SHARE.length), ...(this.to[id] ? ["--to", this.to[id]] : [])]; }

  button(box, j) { this.shared.buttons(box, this.view.button("own-share", "Share", (cx) => { delete this.link[SHARE + j.mine]; this.view.jobs.open(SHARE + j.mine, cx); })); }

  /** The page was read: the boxes it asks in are made now, never while drawing. */
  took(got) { if (got.words === false) for (const key of Object.keys(ASKED)) this.view.box(`own:${key}`, ASKED[key]); }

  /** Read the page again: a session may have changed the copy. */
  again(id, cx) {
    delete this.shared.data[id];
    delete this.shared.said[id];
    this.shared.ensure(id, cx);
    cx.notify();
  }

  page(box, id) {
    const { view, shared } = this, t = theme(), got = shared.data[id], label = id.slice(SHARE.length);
    if (!got) return box.child(shared.say("Looking at what would go…").pt(10));
    const back = view.button("own-back", "Back to the job", (cx) => view.jobs.open(`mac-${label}`, cx));
    if (!got.ok) {
      box.child(shared.say(got.said, t.blocked).pt(10));
      return shared.buttons(box, view.button("own-again", "Look again", (cx) => this.again(id, cx)), back);
    }
    const files = Object.entries(got.files), busy = shared.busy === id, said = shared.said[id], sent = this.link[id] !== undefined;
    box.child(shared.say(this.title(id), t.foreground, view.big(15)).pt(10).font_semibold());
    if (sent) {
      shared.answered(box, id);
      const link = this.link[id];
      return shared.buttons(box, ...(link ? [view.button("own-open", "Open the pull request", (cx) => view.mail.openUrl(lib.openable(link), cx), true)] : []), back);
    }
    box.child(shared.say("Nothing has been sent."));
    if (!got.words) return this.words(box, id, busy);
    shared.head(box, "Where to");
    shared.buttons(box, ...got.places.map((p) => view.button(`own-to-${p.place}`, `${p.place} · ${p.who}`, (cx) => { if (!busy) { this.to[id] = p.place; this.again(id, cx); } }, p.place === got.to)));
    if (!files.length && !got.stops.length) {
      box.child(shared.say("Claude makes the folder that goes: it reads a copy of the program, with the keys it knows taken out, and turns your folders and names into questions. Your own job isn't touched.", t.foreground).pt(6));
    }
    if (files.length) {
      const count = files.map(([, text]) => text.replace(/\n$/, "").split("\n").length);
      shared.head(box, `What goes: ${files.length} ${files.length === 1 ? "file" : "files"}, nothing else`);
      for (const [n, [path, text]] of files.entries()) {
        const key = `own:${id}:${path}`, open = !view.jobs.unfolded.has(key); // all open: every line is seen before it goes
        box.child(h_flex().px(10).py(2).child(view.button(`own-file-${n}`, `${open ? "▾" : "▸"} ${path} · ${count[n]} lines`, (cx) => view.jobs.toggle(key, cx))));
        if (open) box.child(div().w_full().px(10).py(2).child(shared.code(text.replace(/\n$/, "").replaceAll("\t", "    "))));
      }
      shared.head(box, "What stays here");
      box.child(shared.say("Your settings, its log, its results, and all your other jobs.", t.foreground));
    }
    if (files.length || got.stops.length) {
      shared.head(box, "Looked for: keys, addresses, folders with your name, and your own list of words");
      box.child(shared.say(!got.stops.length ? "Nothing stops it. The check finds words, not meaning: read it too." : `${got.stops.length} ${got.stops.length === 1 ? "thing stops" : "things stop"} it:`,
        got.stops.length ? t.blocked : t.foreground));
      for (const why of got.stops) {
        view.placed.push(why);
        box.child(shared.say(why, t.foreground));
      }
      if (got.instead) box.child(shared.say(`${got.to} has a job in the folder ${got.folder} already: this takes its place.`, t.blocked));
      if (got.away) box.child(shared.say(`${got.to} can't be read now: ${got.away}`, t.blocked));
      else if (got.as) box.child(shared.say(`Goes to ${got.at} as ${got.as}: a pull request that somebody there reads and joins.`));
      else if (!got.stops.length) box.child(shared.say("Pick where to, above.", t.foreground));
    }
    if (!busy) {
      const copy = (words, strong) => view.button("own-copy", words, (cx) => shared.press(id, ["copy", label], cx), strong);
      const made = files.length || got.stops.length;
      shared.buttons(box,
        ...(got.shown ? [view.button("own-send", `Send as a proposal to ${got.to}`, (cx) => shared.press(id, ["send", label, "--to", got.to, "--shown", got.shown], cx, (r) => (this.link[id] = r.link)), true)] : []),
        copy(!made ? "Make it with Claude" : got.stops.length ? "Mend it with Claude" : "Change it with Claude", !got.shown && (!made || got.stops.length > 0)),
        view.button("own-again", "Look again", (cx) => this.again(id, cx)), back);
    }
    if (said) shared.answered(box, id);
  }

  /** The list of words is empty: it asks for the two that matter most, before anything is looked at. */
  words(box, id, busy) {
    const { view, shared } = this, t = theme();
    shared.head(box, "First: words that must never go");
    box.child(shared.say("They stay on this Mac, in your own list, and stop whatever you share. With a * in front, as *acme, one is found inside longer words too.", t.foreground));
    for (const key of Object.keys(ASKED)) {
      const input = view.inputs.get(`own:${key}`);
      box.child(shared.say(ASKED[key], t.foreground));
      if (input) box.child(h_flex().px(10).py(2).child(div().w_full().max_w(420).border(1).border_color(t.border).rounded(6).px(8).py(2).child(Input.new(input))));
    }
    const typed = () => Object.keys(ASKED).map((key) => view.inputs.get(`own:${key}`)?.value().trim() ?? "");
    if (!busy) {
      shared.buttons(box, view.button("own-words", "Put them on my list", (cx) => {
        if (typed().some((w) => !w)) { shared.said[id] = ["Fill in both.", true]; return cx.notify(); }
        shared.press(id, ["words", ...typed().map((w) => `--word=${w}`)], cx, (_, cx) => this.again(id, cx));
      }, true));
    }
    shared.answered(box, id);
  }
}
