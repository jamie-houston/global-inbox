// The Settings screen, behind the gear (at the foot of the buttons at the left, or beside Refresh): the buttons at the left, the views, how
// Overview looks and the front desk talks, every setting of the file, what this computer has on, and what is new. It takes the place of what is under the words on top.
// Whether it is open is `shaping.box === "edit"` (list-shaping.js), which also draws the first two parts. What this computer has and the
// release notes are `task-session this-computer`'s, read when the screen opens and at Refresh.
import { div } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { theme } from "herdr";
import * as lib from "./lib.js";
import * as walk from "./walk.js";

const NOTES = 8; // release notes at a time: a draw has a limit

export const open = (view) => view.views.shaping.box === "edit";

export function show(view, cx) {
  view.walk = null; // opened over it: a first install's comes back the next time Overview opens
  view.endSearch(cx, false);
  view.views.shaping.shut(cx);
  view.views.shaping.open("edit");
  view.notice = view.settingSaid = null;
  view.notes = NOTES;
  view.settingsScroll.scroll_to_item(0);
  read(view, cx);
  cx.notify();
}

/** Done, or the gear again: names typed over are kept, and the screen closes when they are. */
export function done(view, cx) { view.views.shaping.rename(cx, true); }

/** The gear. */
export function press(view, cx) { return open(view) ? done(view, cx) : show(view, cx); }

export function read(view, cx) {
  cx.spawn(async (cx) => {
    try {
      const r = await view.session(["this-computer"]);
      view.computer = r.code === 0 ? JSON.parse(r.stdout) : { failed: true };
    } catch { view.computer = { failed: true }; }
    cx.notify();
  });
}

/** Another way for the front desk to talk, from its next start. */
function talk(view, name, cx) {
  if (view.busy.has("tone")) return;
  view.busy.set("tone", name);
  view.toneSaid = null;
  cx.notify();
  cx.spawn(async (cx) => {
    const r = await view.session(["personality", name]).catch((e) => ({ code: 1, stderr: String(e?.message ?? e) }));
    view.toneSaid = r.code === 0 ? r.stdout.trim() : lib.plain((r.stderr || r.stdout || "").trim() || "That didn't work.");
    view.busy.delete("tone");
    read(view, cx);
    cx.notify();
  });
}

export function draw(view, root) {
  const t = theme(), { shaping } = view.views;
  const bar = h_flex().id("settings-bar").w_full().flex_wrap().gap(6).items_center().px(10).py(4);
  root.child(bar.child(div().flex_1().min_w(0).font_semibold().child("Settings")).child(view.button("edit-done", "Done", (cx) => done(view, cx), true, t)));
  shaping.foot(root, false); // what the last change did, with its Undo: in sight however far down the screen is
  if (view.notice) root.child(div().px(10).py(4).text_size(12).text_color(t.blocked).child(view.notice));
  const page = v_flex().id("settings").flex_1().min_h(0).w_full().overflow_y_scrollbar().track_scroll(view.settingsScroll).gap(14).px(10).py(6).pb(16);
  const head = (box, words) => box.child(div().text_size(12).font_semibold().child(words));
  page.child(h_flex().w_full().child(view.button("tour", "Show me around", (cx) => walk.show(view, cx), false, t)));
  if (view.computer?.settings?.length) page.child(fresh(view, head, t));
  for (const part of shaping.sections(head, t)) page.child(part);
  page.child(look(view, head, t)).child(all(view, head, t)).child(computer(view, head, t)).child(news(view, head, t));
  return root.child(page);
}

/** A press on a setting (core/settings_list.py). `gi` says what it did; then the screen and the line are read anew. */
function choose(view, name, what, cx, id = "mac-setting-") {
  if (view.busy.has("setting")) return;
  view.busy.set("setting", name);
  view.settingSaid = null;
  cx.notify();
  cx.spawn(async (cx) => {
    try {
      const got = JSON.parse((await view.gi(["jobs", "--json", "--press", `${id}${name}`, what], 45000)).stdout);
      view.settingSaid = got.ok ? null : [name, got.said];
    } catch {
      view.settingSaid = [name, "No reply, so it may have been saved. Look again before you press."];
    }
    view.busy.delete("setting");
    await view.lookAlone(); // the Front desk button comes and goes with its setting
    read(view, cx);
    view.jobs.read(cx, true);
    cx.notify();
  });
}

/** What an update brought, until it is chosen. */
function fresh(view, head, t) {
  const box = v_flex().id("new-settings").w_full().gap(8);
  head(box, "New since your update");
  const line = (words, color = t.dim) => div().w_full().min_w(0).text_size(11.5).text_color(color).child(words);
  const [asked, said] = view.settingSaid ?? [];
  for (const row of view.computer.settings) {
    const one = v_flex().w_full().min_w(0).gap(3).child(line(row.what, t.foreground))
      .child(line(`${row.name} · ${row.head === "changed" ? `the default changed: was ${row.was}, is now ${row.now}` : `now: ${row.now}`}`));
    if (row.note) one.child(line(row.note));
    if (row.add) one.child(line(row.add));
    const buttons = row.choices.length
      ? row.choices.map((c, i) => view.button(`set-${row.name}-${i}`, c.label, (cx) => choose(view, row.name, JSON.stringify([null, c.value]), cx), c.on))
      : [view.button(`got-${row.name}`, "Got it", (cx) => choose(view, row.name, "got", cx))];
    one.child(h_flex().flex_wrap().gap(6).children(buttons));
    if (asked === row.name) one.child(line(said, t.blocked)); // at what was pressed
    box.child(one);
  }
  return box;
}

/** Every setting that counts on this computer, in groups; a switch where the screen may write, else the line for the file. */
function all(view, head, t) {
  const box = v_flex().id("all-settings").w_full().gap(8), got = view.computer?.all;
  head(box, "All settings");
  if (!got?.groups) return box.child(line(unread(view), t.dim));
  box.child(line(`What has no buttons is changed in ${got.file}.`, t.dim));
  for (const group of got.groups) {
    box.child(div().pt(4).text_size(12).text_color(t.muted).child(group.name));
    for (const row of group.rows) box.child(settingRow(view, row, t));
  }
  return box;
}

const line = (words, color) => div().w_full().min_w(0).text_size(11.5).text_color(color).child(words);
const unread = (view) => (!view.computer ? "Reading…" : `Can't read ${view.computer.all?.file ?? "the settings"}.`);

/** Where the notes and the code are: their two rows, as under All settings. Also a page of the walk-through. */
export function folders(view, t) {
  const box = v_flex().id("folders").w_full().gap(8), got = view.computer?.all;
  const rows = got?.groups?.flatMap((g) => g.rows).filter((r) => r.name === "vault" || r.name === "repos_folder");
  if (!rows) return box.child(line(unread(view), t.dim));
  for (const row of rows) box.child(settingRow(view, row, t));
  return box.child(line(`What has no buttons is changed in ${got.file}.`, t.dim));
}

function settingRow(view, row, t, id = "all") {
  const [asked, said] = view.settingSaid ?? [];
  const one = v_flex().w_full().min_w(0).gap(2).child(line(row.what, t.foreground))
    .child(line(`${row.name} · ${lib.clip(row.now, 80)}${row.add ? ` · to set it: ${row.add}` : ""}`, t.dim));
  if (row.choices.length) {
    if (row.note) one.child(line(row.note, t.dim));
    const buttons = row.choices.map((c, i) => view.button(`${id}-${row.name}-${i}`, c.label,
      (cx) => { if (!c.on) choose(view, row.name, JSON.stringify([row.shown, c.value]), cx, "mac-setting-turn-"); }, c.on));
    one.child(h_flex().flex_wrap().gap(6).children(buttons));
  }
  if (asked === row.name && row.choices.length) one.child(line(said, t.blocked));
  return one;
}

const switches = (t, words) => h_flex().w_full().flex_wrap().gap(6).items_center().child(div().text_size(12).text_color(t.dim).child(words));

/** Lines or Cards. */
export function showAs(view, t) {
  const cards = (on) => (cx) => { view.asCards = on; view.save(); cx.notify(); };
  return switches(t, "Show as").child(view.button("cards-off", "Lines", cards(false), !view.asCards, t)).child(view.button("cards-on", "Cards", cards(true), !!view.asCards, t));
}

function onOff(view, t, id, words, is, set) {
  return switches(t, words).child(view.button(`${id}-off`, "Off", (cx) => view[set](false, cx), !is, t)).child(view.button(`${id}-on`, "On", (cx) => view[set](true, cx), !!is, t));
}

export const railSwitch = (view, t) => onOff(view, t, "rail", "Buttons at the left", view.rail, "showRail");

// an estimate until it is measured, by the price list of `cost-facts`. Here, as `core/` names no agent and the desk is always Claude's
const DESK_COST = "It uses your own Claude plan, no extra bill: roughly a tenth of a week of Claude Pro for 20 questions a day, five days (an estimate). Off, or never opened, it uses nothing.";

/** The front desk and how it talks: also a page of the walk-through. Without a server its switch comes first; where none is, no ways to talk. */
export function frontDesk(view, box, t) {
  const row = view.alone && view.computer?.all?.groups?.flatMap((g) => g.rows).find((r) => r.name === "front_desk");
  if (row) box.child(settingRow(view, row, t, "desk")).child(line(DESK_COST, t.dim));
  if (view.computer?.desk_left) box.child(line("The front desk you opened is still open. Nothing more is sent to it: close it when you like.", t.foreground));
  if (view.computer?.desk !== false) tones(view, box, t);
  return box;
}

/** The switches, and the front desk's way to talk. */
function look(view, head, t) {
  const box = v_flex().id("look").w_full().gap(6);
  head(box, "Look");
  box.child(showAs(view, t)).child(onOff(view, t, "sessions", "All live sessions", view.listSessions, "showSessions"))
    .child(onOff(view, t, "pick", "Pick a project once", view.pickOne, "showPick")).child(railSwitch(view, t));
  return frontDesk(view, box, t);
}

function tones(view, box, t) {
  const got = view.computer?.tones, dim = (words) => div().w_full().text_size(12).text_color(t.dim).child(words);
  box.child(div().pt(4).text_size(12).text_color(t.dim).child("The front desk talks"));
  if (!got) return box.child(dim(view.computer?.failed ? "Can't read the ways to talk." : "Reading…"));
  if (got.soul) box.child(dim("Your own soul.md counts, so none of these is on."));
  else if (got.own) box.child(dim("Your own text in personality.md is on. Picking one here keeps it beside that file."));
  for (const tone of got.ready) {
    const name = tone.name[0].toUpperCase() + tone.name.slice(1);
    const row = h_flex().w_full().gap(8).items_start();
    const pick = got.soul ? div().text_size(12).child(name) : view.button(`tone-${tone.name}`, view.busy.get("tone") === tone.name ? "Saving…" : name, (cx) => talk(view, tone.name, cx), tone.on, t);
    row.child(div().w(64).flex_none().child(pick));
    box.child(row.child(v_flex().flex_1().min_w(0).text_size(11.5).text_color(t.dim).children(tone.sounds.map((words) => div().w_full().child(words)))));
  }
  if (view.toneSaid) box.child(div().w_full().text_size(12).child(view.toneSaid));
}

/** Read only: nothing is changed here. */
function computer(view, head, t) {
  const box = v_flex().id("this-computer").w_full().gap(4), got = view.computer;
  head(box, "This computer");
  const say = (words) => box.child(div().w_full().text_size(12).text_color(t.muted).child(words));
  if (!got) say("Reading…");
  else if (got.failed) say("Can't read it. `task-session this-computer` in a terminal says why.");
  else {
    say(got.version ? `Version ${got.version}` : "Not an installed version");
    say(got.server ? "With a server" : "No server: everything is on this Mac");
    say(got.sources.length ? `Sources: ${got.sources.map((s) => lib.clip(s, 40)).join(", ")}` : "No sources");
  }
  return box;
}

function news(view, head, t) {
  const box = v_flex().id("whats-new").w_full().gap(8), all = view.computer?.news;
  head(box, "What's new");
  const dim = (words) => div().w_full().text_size(12).text_color(t.dim).child(words);
  if (!all?.length) return box.child(dim(!view.computer ? "Reading…" : "No notes to show."));
  for (const note of all.slice(0, view.notes ?? NOTES)) {
    box.child(v_flex().w_full().gap(2).child(div().w_full().text_size(12).child(note.title)).children(note.lines.map((words) => dim(words))));
  }
  if (all.length > (view.notes ?? NOTES)) box.child(h_flex().child(view.button("notes-more", "Show older", (cx) => { view.notes = (view.notes ?? NOTES) + NOTES; cx.notify(); }, false, t)));
  return box;
}
