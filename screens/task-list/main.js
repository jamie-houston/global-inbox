// "Overview", first called "Needs me": see and answer the agents' queue, and the projects. A tab of its own (`tab.new {mod}`), opened from the
// command palette. It only draws: `gi questions | queue | show | status --json` are the whole answer, its buttons run `gi`.
import { View, div } from "gpui-kit";
import { v_flex, h_flex, InputState, Input, ScrollHandle, TextView } from "gpui-base";
import { checking, closeOverlay, exec, home, layout, layoutOptions, openOverlay, panes, props, readTextFile, run, setShared, settings, shared, spaces, terminals, theme, window } from "herdr";
import * as lib from "./lib.js";
import { Mail, TODOIST } from "./mail.js";
import { TASKS, keeps } from "./list-shape.js";
import { Views } from "./list-views.js";
import { kidsOf, Topics } from "./topics.js";
import { bubble, messageLine, note } from "./talks.js";
import * as ask from "./ask-box.js";
import * as pick from "./pick.js";
import * as rail from "./rail.js";
import * as settingsPage from "./settings.js";
import * as walk from "./walk.js";
import { detailsPage, fold } from "./page.js";
import { Plans } from "./card-plan.js";
import preview from "./preview.js";
import { Jobs } from "./jobs.js";
import { newsLine } from "./news.js";
import { Row } from "./row.js";
import { InBrowser } from "./in-browser.js";

const MOD = "task-list"; // the folder name this mod is installed under
const WHOSE = "needs-me.whose"; // shared: the picked "whose", so the popup (a second copy of this mod) can set it
const VIEW = "needs-me.view"; // shared: what the list looked like when the user left it
const BOARD = "needs-me.board"; // shared: the last task list read, so a tab opened while Todoist can't be reached has something to show
/** The live copies by their mod: Overview, and Details beside it (view-details). Herdr runs all panels in one place, so each sees what the other has read
 *  and is sending; it ends with the window. What is typed and marked is kept apart, under `lib.TYPED`. */
const copies = () => (globalThis.overviewCopies ??= new Map());
const AWAY = "needs-me.chats"; // shared: marks of the chat questions that were put away or replied to. No word of them is in a mark
const BESIDE = { send: "answer", feedback: "discuss", "not-right": "not-right" }; // what the button beside a card's box does
const ORANGE = "#e8833a"; // a session asks leave for something
const DOT = { green: "ansi2", red: "ansi1", yellow: "ansi3", grey: "dim" };

export default class NeedsMe extends View {
  get mod() { return MOD; }
  get title() { return "Overview"; }
  get hands() { return true; } // may it hand a card on to Details?

  init(_props, cx) {
    this.placed = []; // what stands where, in the order it was drawn
    this.menu = checking() ? preview?.menu ?? null : props()?.menu ?? null;
    if (this.menu) return; // a popup (the "whose" choices): it draws them and sets one, and runs nothing else
    this.column = !!props()?.column; // the block at the left of the layout; false: a tab
    this.narrow = this.column; // one thing at a time; the measured width decides once there is one (`sized`)
    this.main = false; // what is pressed opens in Details, in the main pane (`turned`)
    this.there = null; // what is open there
    if (!checking() && this.oneOverview(cx)) return;
    this.listScroll = ScrollHandle.new(); // Messages' lines and the search's results: kept while a card takes their place
    this.foundScroll = ScrollHandle.new();
    this.cardScroll = ScrollHandle.new(); // of a topic the search found
    this.settingsScroll = ScrollHandle.new();
    this.lookedAt = 0;
    this.word = "topics";
    this.pick = null;
    this.data = null;
    this.mail = new Mail(this); // the Mail word: its own list, card and buttons
    this.topics = new Topics(this); // the Projects word, its two sides
    this.jobs = new Jobs(this); // what runs by itself, under the word Jobs
    this.inBrowser = new InBrowser(this); // under them: the page for this Mac's own browsers
    this.views = new Views(this); // All projects' buttons, and the list of a pressed one
    this.inPlace = null; // the card drawn in its place in a list, for the plan's button under it
    this.lead = null; // the card a link opened, {id}: it stands on top, as its own line may be far down
    this.reveal = null; // the card just opened, until the list has been scrolled to it
    this.plans = new Plans(this); // a plan's card, part by part
    this.sessions = null; // Herdr's live list: {stopped, labelled}
    this.prompts = new Map(); // what each stopped session asks, by its address: {turn, msg, got}. Only here: never in the view, the kept words or a log
    this.asked = null; // the prompt the owner opened: {pick, is}. A permission shows its buttons for that very one only
    this.keptOpen = {}; // with buttons at the left: button -> what was open under it, {pick} or {topic, key}
    this.moreCard = null; // the task card whose "More" is open
    this.rowMore = new Set(); // the cards in the list whose "More" is unfolded
    this.foundOpen = new Set(); // what is unfolded of what a lookup found, by card and part
    this.thread = null; // `gi show` for the picked task
    this.error = null; // why the last refresh failed, in gi's words
    this.notice = null; // why the last button failed
    this.busy = new Map(); // what runs now: a card (`keyOf`), "worker" or "views" -> its command. Different ones may overlap, the same one never
    this.reads = 0; // reads of the lists started, and the newest one shown: a slow older one never replaces a newer
    this.shown = 0;
    this.snoozing = false; // the picked card's snooze choices are showing
    this.talk = lib.TALK; // Messages: with people or between agents, from or to whom, which page
    this.heard = null; // the last messages read: {mine, agents, failed}
    this.changing = null; // the picked task's attribute whose choices are showing
    this.unfolded = new Map(); // Projects: what is opened up -> how many lines it shows. Kept with the view
    this.order = []; // the lines as they were when the picked one was last among them: the next one comes from here
    this.movedAt = 0; // when a card last opened by itself
    this.linesDrawn = 0; // by the last draw that ended
    this.shiftedAt = 0; // when what stands where last changed: a press on a card just after it isn't taken
    this.sought = ""; // what is searched for now; "": no search
    this.kind = ""; // search: the one group shown, or all
    this.back = null; // search: {pick} as it was before, for when the box is cleared
    this.hits = null; // search: what was found, worked out apart from the drawing
    this.told = null; // what a button said when it worked, on its card: {pick, words}
    this.status = null;
    this.popup = false; // setting `whosePopup`; off: the choices open in a row under the picker
    this.picking = false; // the row of choices is showing
    this.previewWhose = null;
    this.herdrView = null; // check only: a made-up spaces() and own tab
    this.query = lib.PLAIN; // the table of tasks: its filters, grouping and order, from the view (list-views.js)
    this.menu2 = null; // Messages: the open choices, in a row under it: {kind: "who"}
    this.choosingAgent = false; // the pressed view's agent choices are showing
    this.said = false; // "What it did" is open
    this.closing = new Map(); // a card's `closes` -> timer: "Done" and "Close" wait 4 s, and Undo cancels it (as the Tasks panel)
    this.holds = new Map(); // an answer pressed and not sent yet (`keyOf`, or "change:ID") -> its timer: Undo cancels it
    this.closed = new Set(); // ids written as done, hidden until the list is read again
    this.added = []; // kept with the view: lines posted with the add box: {text, id, said, done, bad}
    this.last = null; // the last good task list: {board, at}
    this.checkedAt = 0;
    this.alone = false; // no server in this Mac's settings: read before each reading of the lists
    this.own = false; // or does it have a task list of its own (`"tasks": "local"`)
    this.desk = null; // the Front desk button's words, where this Mac has no server and has one switched on: read with `alone`
    this.page = null; // the phone page's address, which a copied link is made of: read with `alone`; none, no Copy link
    this.linkAt = 0; // the last clicked link taken from link.js, by its time
    this.wanted = null; // the linked card waiting for a read that has it: {id, after}
    this.linked = null; // what is said of a linked card that can't just be opened: {words, off?}
    this.cardRow = new Row(this);
    const was = shared(VIEW) ?? {}; // what the list looked like when the user left it, kept by Herdr
    const { words, plans, ...bare } = was, older = words || plans; // before Details they were in the view: a version from then ran last, also after an undo
    const typed = older || !shared(lib.TYPED) ? { n: (shared(lib.TYPED)?.n ?? 0) + 1, words: words ?? {}, plans: plans ?? {} } : shared(lib.TYPED);
    if (!checking() && typed !== shared(lib.TYPED)) { setShared(lib.TYPED, typed); if (older) setShared(VIEW, bare); }
    this.typedN = typed.n; // the last change of the typed words taken in
    this.savedWords = typed.words;
    this.savedMarks = Object.fromEntries(Object.entries(typed.plans).map(([line, m]) => [line, JSON.stringify(m)])); // as they were last kept or taken in
    this.savedView = JSON.stringify(was);
    this.last = shared(BOARD) ?? null;
    if (!checking()) {
      this.listSessions = !!was.sessions;
      this.pickOne = !!was.pickOne;
      this.rail = !!was.rail;
      this.keptOpen = (was.rail && was.under) || {};
      this.word = lib.wordOf(was.word, this.listSessions);
      this.pick = was.pick ?? null;
      this.cardRow.kept = was.row ?? null;
      if (was.talk) this.talk = { ...lib.TALK, ...was.talk };
      if (was.kept) this.topics.kept = new Set(was.kept);
      if (!["needs", "questions", "tasks"].includes(was.word)) { // a view kept on Needs you or Tasks opens All projects, whatever was picked before
        this.topics.open = was.topic ?? null;
        this.topics.proj = was.proj ?? null;
      }
      this.topics.inside = !!(was.inside || this.topics.open || this.topics.proj || was.word === "tasks" || was.mode === "tasks");
      if (was.lent && lib.sameWhose(this.whose, was.lent.to)) setShared(WHOSE, was.lent.from); // a saved filter of before narrowed the whole page
      this.unfolded = new Map(was.unfolded ?? []);
      this.added = was.added ?? [];
      this.asCards = !!was.cards;
      this.views.on = was.view ?? "";
      this.views.draft = was.draft ?? (!was.view && (was.word === "tasks" || was.mode === "tasks") ? TASKS : null);
      this.views.sync();
      this.plans.marks = JSON.parse(JSON.stringify(typed.plans));
    }
    this.came = lib.cameFrom(...this.herd(), was.from ?? null);
    this.inputs = new Map(); // line id -> its words box. Made when data arrives: Herdr refuses InputState.new() while drawing
    if (checking()) { // `herdr-app check` draws one frame and runs no later state: a made-up state in preview.js shows each one
      if (preview) this.apply(preview);
      return;
    }
    copies().set(this.mod, this);
    this.begin(cx);
  }

  /** What a live copy reads and runs, and when. */
  begin(cx) {
    this.save();
    if (!this.column) cx.spawn(async () => this.rename()); // a block has no tab of its own to name
    cx.timer.every(10000, (cx) => {
      if (!window()?.visible) return;
      this.refresh(cx);
      this.mail.tick(cx);
      if (Date.now() - this.checkedAt >= 10000) this.checkAdded(cx);
    });
    // a session stopped at a question shows within 15 s, and goes once answered; an open Decisions page shows a change to its file
    cx.timer.every(5000, (cx) => { this.watchSessions(cx); if (window()?.visible) { this.topics.readDecided(cx); this.topics.readItems(cx); } });
    this.refresh(cx);
    this.mail.refresh(cx);
    this.takeLink(cx); // a link that opened this tab
    if (this.mod !== lib.DETAILS) walk.look(this, cx); // a first install: it shows itself
    // What was pressed on the phone's page: taken in once a minute, also when the tab isn't in front. A failure waits for the next minute.
    // Then, if there is room, the next look at a topic that was handed over begins: only here, so with Overview shut none does.
    cx.timer.every(60000, () => this.session(["presses"], 180000).catch(() => {}).then(() => this.session(["room"], 60000)).catch(() => {}));
  }

  /** The panel was closed: what still waits for Undo goes out now. */
  async close(cx) {
    const held = cx ? [...this.holds.values(), ...this.closing.values()] : [];
    for (const x of held) { x.cancel(); x.send(cx); }
    if (held.length) await new Promise((go) => cx.timer.after(1, go)); // the commands have begun, and run on
    if (copies().get(this.mod) === this) copies().delete(this.mod);
  }

  /** The other copy, if it runs. */
  get other() { for (const [mod, copy] of copies()) if (mod !== this.mod) return copy; return null; }
  /** Is this card's command waiting its 4 s here, or running? */
  sends(c) { const key = this.keyOf(c); return this.holds.has(key) || this.busy.has(key) || this.closing.has(c.closes); }
  /** Is it on its way from the other copy? Then it can't be pressed here. */
  sentThere(c) { return !!this.other?.sends(c); }

  // --- details in the main pane: a question, plan, topic or task opens in one tab there, and this stays the list ---

  /** Does this line open in Details? Messages and answers stay here. */
  handsOver(id) { return this.main && !!id && !/^[ma]:/.test(id); }

  toDetails(what) {
    const { key, value, commands } = lib.opens({ layout: layout(), options: layoutOptions(), panes: panes(), spaces: spaces() }, what);
    setShared(key, value);
    for (const [command, args] of commands) run(command, args);
    this.keepOpen(what);
  }

  get railed() { return this.rail && this.mod !== lib.DETAILS; }

  /** With buttons at the left, each keeps what was last opened under it, by its id alone. */
  keepOpen({ pick: id, topic, key }) {
    if (!this.railed) return;
    this.keptOpen[rail.lit(this)] = id ? { pick: id } : { topic, key };
    rail.forget(this);
    this.save();
  }

  /** The switch "Buttons at the left", on the Settings screen. */
  showRail(on, cx) {
    this.rail = on;
    this.views.turn++; // a reading that began before this has no row
    if (on) cx.spawn(async (cx) => { await this.views.readStrip(); this.settle(cx); cx.notify(); });
    if (!on) {
      this.keptOpen = {};
      if (this.views.there?.work) this.views.there = null;
    }
    this.save();
    cx.notify();
  }

  /** Go to the front desk, or open it (`task-session front-desk`): the command sees to it that there is one. */
  openDesk(cx) {
    cx.spawn(async (cx) => {
      const r = await this.session(["front-desk"], 60000).catch((e) => ({ code: 1, stderr: String(e?.message ?? e) }));
      if (r.code !== 0) this.notice = lib.plain((r.stderr || r.stdout || "").trim() || "The front desk didn't open.");
      cx.notify();
    });
  }

  /** "Edit", under the buttons at the left: the Settings screen, which begins with them. */
  editButtons(cx) { settingsPage.show(this, cx); }

  /** The setting was switched. A card that is open here goes back to its line, unless its answer is still on its way. */
  turned(cx) {
    if (this.main) [this.topics.open, this.topics.trail] = [this.topics.open?.startsWith("card:") ? this.topics.open : null, []];
    this.settle(cx);
    this.save();
    cx.notify();
  }

  /** With the column in the layout there is one Overview: a tab of it closes, and one just opened (the palette, a saved tab) shows the column
   *  instead. So `presses` runs once. true: this copy is that tab, and does nothing more. */
  oneOverview(cx) {
    const block = lib.columnOf(layout());
    if (!block) return false;
    const close = () => {
      const all = panes(), mine = all.filter((p) => p.mod === MOD);
      // closing the shown tab, Herdr takes the one to its right: the user would type into another session. So go left first, where they were
      const tabs = spaces().find((s) => s.active)?.tabs ?? [], at = tabs.findIndex((t) => t.active);
      const goes = (t) => mine.some((p) => p.tab === t.id) && all.every((p) => p.tab !== t.id || p.mod === MOD);
      const left = tabs[at] && goes(tabs[at]) && tabs.slice(0, at).reverse().find((t) => !goes(t));
      if (left) run("tab.select", { id: left.id });
      for (const p of mine) run("pane.close", { pane: p.pane });
    };
    if (this.column) { close(); return false; }
    run("layout.show", { id: block });
    cx.timer.after(100, close); // a tab just opened isn't in `panes()` yet while it starts
    return (this.handed = true);
  }

  /** The width Herdr measured, in window px. Under `lib.TWO_SIDES` of ours, one thing shows at a time, in a tab too. */
  sized(width, cx) {
    const narrow = width / (settings()?.zoom || 1) < lib.TWO_SIDES;
    if (narrow === this.narrow) return;
    this.narrow = narrow;
    this.settle(cx);
    cx.notify();
  }

  /** Narrow: does the picked card (or what the search found) take the whole width? */
  cardOpen() {
    const p = this.pick;
    if (!p || !this.data) return false;
    if (this.sought) return true;
    if (p.startsWith("p:") || p.startsWith("a:")) return false;
    if (this.word === "messages" && !this.messages().some((l) => l.id === p)) return false;
    const c = lib.card(this.data, p, null);
    return c ? this.word === "messages" || this.shows(c.project) : !!(this.inputs.get(p)?.value() || this.plans.typed(p));
  }

  /** A button pressed here counts as having looked (the 08:00 summary stays away), at most once a minute. */
  looked(cx) {
    if (!cx?.spawn || Date.now() - this.lookedAt < 60000) return;
    this.lookedAt = Date.now();
    cx.spawn(async () => {
      try { if ((await this.session(["looked"])).code !== 0) this.lookedAt = 0; } catch (e) { this.lookedAt = 0; }
    });
  }

  /** A pane without a name gets the folder's ("task-list") as its header. A tab opened before the rename keeps its old name until someone changes it. */
  rename() {
    const own = panes().filter((p) => p.mod === this.mod);
    for (const p of own) if (!p.name) run("pane.rename", { pane: p.pane, name: this.title });
    const mine = new Set(own.map((p) => p.tab));
    for (const s of spaces()) for (const t of s.tabs) if (mine.has(t.id) && t.name === "Needs me") run("tab.rename", { id: t.id, name: "Overview" });
    for (const p of panes()) if (p.mod === "view-any") run("pane.close", { pane: p.pane }); // "Any view" was taken out: a tab of it left open shows nothing
  }

  /** Which sessions are stopped at a question, and which tasks have a live one. */
  liveSessions() {
    const list = checking() ? this.herdrView?.terminals ?? [] : terminals();
    const read = (s) => { const p = this.promptOf(s); return p ? { ...s, prompt: p } : s; }, resting = lib.restingSessions(list).map(read);
    const front = resting.some((s) => s.prompt) ? this.inSight() : [], away = shared(AWAY) ?? [];
    return { stopped: [...lib.stoppedSessions(list).map(read), ...resting.filter((s) => lib.showsChat(s, away, front))], labelled: lib.labelledTasks(list), ...(this.readsLive && { live: lib.liveAgents(list) }) };
  }

  /** The terminals in the tab that is in front. */
  inSight() {
    const tab = spaces().find((s) => s.active)?.tabs.find((t) => t.active)?.id;
    return panes().filter((p) => tab && p.tab === tab && p.terminal).map((p) => p.terminal);
  }

  /** This question isn't shown again, in this copy or the other. */
  putAway(c) {
    if (c.marks?.length) setShared(AWAY, [...new Set([...(shared(AWAY) ?? []), c.marks[c.marks.length - 1]])].slice(-300));
  }

  /** What was read off its window, here or by the other copy, as long as Herdr says the same of it. */
  promptOf(s) {
    const read = (copy) => { const p = copy?.prompts.get(s.address); return p && p.turn === s.turn && p.msg === s.msg ? p.got : null; };
    return read(this) ?? read(this.other);
  }

  /** Read the windows of stopped sessions: one that is new or changed, and the open one each time, as the same words may be a new prompt. The chat of one that
   *  rests is read once a turn: again only when it hasn't rested long enough, or couldn't be read. */
  readPrompts(cx) {
    const stopped = [...(this.data?.stopped ?? []).filter((s) => !s.rests), ...lib.restingSessions(checking() ? [] : terminals())];
    for (const address of this.prompts.keys()) if (!stopped.some((s) => s.address === address)) this.prompts.delete(address);
    for (const s of stopped) {
      const id = `w:${s.address}`, was = this.prompts.get(s.address), same = was && was.turn === s.turn && was.msg === s.msg;
      if (was?.reads || (same && was.got && (s.rests || this.pick !== id)) || (same && was.until > Date.now()) || (s.rests && this.promptOf(s)) || this.holds.has(id) || this.busy.has(id)) continue;
      if (s.rests && [...this.prompts.values()].filter((p) => p.reads).length > 2) continue; // many sessions at the start: a few at a time
      const now = { turn: s.turn, msg: s.msg, got: same ? was.got : null, reads: true };
      this.prompts.set(s.address, now);
      cx.spawn(async (cx) => {
        let got = null, read = false;
        try {
          const r = await this.session(["prompt", s.address]);
          if (r.code === 0) { got = JSON.parse(r.stdout); read = true; }
        } catch (e) { /* stays the line with Go to session */ }
        now.reads = false;
        if (this.prompts.get(s.address) !== now || this.holds.has(id) || this.busy.has(id)) return; // what was pressed is still the one that was seen
        const old = now.got?.is;
        if (s.rests) {
          if (got?.kind === "later" || !read) { now.until = Date.now() + (got?.in ?? 60) * 1000; return; }
          got ??= { kind: "none" };
        }
        now.got = got ?? { kind: "unread" };
        if (now.got.is === old && old) return;
        if (this.pick === id) this.movedAt = Date.now(); // other buttons under the pointer: the second half of a click presses none
        if (this.asked?.pick === id && !this.asked.is && !old) this.asked.is = now.got.is; // opened before it was read
        this.inputs.delete(id); // words for another prompt don't go to this one
        this.watchSessions(cx);
      });
    }
  }

  /** Overview as a tab has the number in its name. A name given by hand stays, with the number after it. */
  numberTab() {
    if (this.column || this.main || !this.data) return;
    const n = lib.counts(this.data, this.whose).needs, mine = new Set(panes().filter((p) => p.mod === this.mod).map((p) => p.tab));
    for (const s of spaces()) for (const t of s.tabs) {
      if (!mine.has(t.id)) continue;
      const bare = String(t.name ?? "").replace(/ \(\d+\)$/, "").replace(/^Needs me$/, "") || this.title, name = n ? `${bare} (${n})` : bare;
      if (name !== t.name && (n || t.name)) run("tab.rename", { id: t.id, name });
    }
  }

  /** Is Herdr's live list of agents read: for the list of all sessions, or a view of topics and sessions that is shown. */
  get readsLive() { return this.listSessions || !!this.views?.wantsLive; }

  /** The switch of the list of all sessions, on the Settings screen. Off, nothing of it is read, unless a view shows sessions. */
  showSessions(on, cx) {
    this.listSessions = on;
    if (this.data) {
      const { live, ...rest } = this.data;
      this.data = { ...rest, ...this.liveSessions() };
    }
    if (!on && this.word === "sessions") this.word = "topics";
    this.save();
    cx.notify();
  }

  /** The switch "Pick a project once", on the Settings screen. Off, nothing but the open page looks at the pick. */
  showPick(on, cx) {
    const was = this.picked;
    this.pickOne = on;
    this.choosingPick = false;
    if (!on && was) { this.topics.proj = this.topics.open = null; this.topics.inside = false; }
    if (on && shared(WHOSE)?.kind === "project") return this.setWhose(shared(WHOSE), cx); // one chosen before is the pick now
    this.save();
    cx.notify();
  }

  get picked() { return pick.picked(this); }

  /** The list of all sessions, worked out once in a draw: the word on top counts in it. */
  get allSessions() { return lib.perDraw("sessions.all", () => lib.sessionList(this.topics.data, this.data?.live)); }

  watchSessions(cx) {
    if (!window()?.visible || !this.data) return;
    this.readPrompts(cx);
    const now = this.liveSessions();
    const { stopped, labelled, live } = this.data;
    if (JSON.stringify(now) === JSON.stringify({ stopped, labelled, ...(this.readsLive && { live }) })) return;
    this.data = { ...this.data, ...now };
    if (this.views.wantsLive) this.views.prepare(); // worked out here, not in the draw, and only when a state changed
    this.makeBoxes();
    this.settle(cx);
    this.lookSoon(cx);
    cx.notify();
  }

  /** The window of a stopped session: one without a pane (a worker's) gets a tab first, as `task-session` does. */
  goWindow(address) {
    if (!panes().some((p) => p.terminal === address)) run("terminal.keep", { terminal: address, place: "tab" });
    run("agent.focus", { terminal: address });
  }

  apply(s) {
    this.walk = s.walk ?? null;
    this.listSessions = !!s.sessions;
    this.pickOne = !!s.pickOne;
    this.rail = !!s.rail;
    this.choosingPick = !!s.choosingPick;
    this.word = lib.wordOf(s.word, this.listSessions);
    this.alone = s.alone ?? false;
    lib.nameList(this.own = s.own ?? false);
    if (this.alone && this.word === "mail") this.word = "topics";
    this.column = s.column ?? false;
    this.narrow = s.narrow ?? this.column;
    this.main = s.main ?? false;
    this.inBrowser.on = s.inBrowser ?? false;
    if (s.jobs) Object.assign(this.jobs, s.jobs, s.jobs.unfolded && { unfolded: new Set(s.jobs.unfolded) });
    if (s.adds) { // shared jobs, made up: what `gi shared` would have said
      const { data, ...rest } = s.adds;
      Object.assign(this.jobs.shared, rest);
      for (const [key, got] of Object.entries(data ?? {})) this.jobs.shared.took(key, got);
    }
    this.newsOpen = s.newsOpen ?? false;
    this.there = s.there ?? null;
    this.data = s.data ?? null;
    this.moreCard = s.moreCard ?? null;
    this.herdrView = s.herdr ?? null;
    for (const [address, got] of Object.entries(s.prompts ?? {})) this.prompts.set(address, got); // made up, for a check
    this.asked = s.asked ?? null;
    if (this.data && this.herdrView?.terminals) this.data = { ...this.data, ...this.liveSessions() };
    this.status = s.status ?? null;
    this.error = s.error ?? null;
    this.notice = s.notice ?? null;
    this.thread = s.thread ?? null;
    this.pick = s.pick ?? null;
    this.snoozing = s.snoozing ?? false;
    this.changing = s.changing ?? null;
    this.talk = { ...lib.TALK, ...s.talk };
    if (this.data) this.data.status = this.status;
    this.previewWhose = s.whose ?? null;
    this.topics.inside = s.inside ?? !!(s.topics?.open || s.topics?.proj || s.word === "tasks");
    this.popup = s.popup ?? false;
    this.picking = s.picking ?? false;
    this.menu2 = s.menu2 ?? null;
    this.busy = new Map(Object.entries(s.busy ?? {}));
    this.foundOpen = new Set(s.found ?? []);
    this.asCards = !!s.cards;
    const { shaping, ...views } = s.views ?? {};
    Object.assign(this.views, { list: null, error: null, strip: null, reds: null, on: "", draft: s.word === "tasks" && !views.on ? TASKS : null, ...views });
    Object.assign(this.views.shaping, shaping);
    this.computer = s.computer ?? null;
    this.settingSaid = s.settingSaid ?? null;
    this.notes = s.notes;
    this.views.sync();
    this.choosingAgent = s.choosingAgent ?? false;
    this.said = s.said ?? false;
    this.closing = new Map(Object.entries(s.closing ?? {}));
    this.added = s.added ?? [];
    this.came = s.came ?? lib.cameFrom(...this.herd(), null);
    this.unfolded = new Map(Object.entries(s.unfolded ?? {}));
    if (this.data) { this.makeBoxes(); this.settle(); }
    if (s.mail) this.mail.apply(s.mail);
    if (s.topics) { this.topics.apply(s.topics); if (this.topics.open) this.sayBox(this.topics.open); this.projectBox(this.topics.proj); if (this.topics.changing) this.box(`change:${this.topics.changing}`, "Your answer now"); }
    this.views.prepare(); // as after a reading, which has the projects by then
    if (s.row) { this.cardRow.kept = { ...s.row, place: this.cardRow.place }; this.cardRow.sent = new Map(s.row.sent); this.pick = s.pick ?? null; }
    for (const [record, got] of Object.entries(s.plans ?? {})) this.plans.put(record, got);
    this.plans.marks = s.marks ?? {};
    this.plans.folds = new Set(s.folds ?? []);
    const shown = this.data && this.pick ? lib.card(this.data, this.pick, null) : null;
    if (shown?.record) this.plans.ready(shown);
    this.sought = s.search ?? "";
    this.kind = s.kind ?? "";
    this.told = s.told ?? null;
    this.linked = s.linked ?? null;
    this.searchBox?.set_value(this.sought);
    if (this.sought && this.data) this.look();
  }

  makeBoxes() {
    if (!this.addBox) { // one box to add a task, one for a date: made now that data has arrived, never while drawing
      this.addBox = InputState.new({ placeholder: "Add a task, then Enter" });
      this.addBox.on("submit", (_e, cx) => this.addTask(cx));
      this.waitBox = InputState.new({ placeholder: "Wait until YYYY-MM-DD" });
      this.waitBox.on("submit", (_e, cx) => this.press("wait", cx));
      this.dueBox = InputState.new({ placeholder: "Due YYYY-MM-DD" });
      this.dueBox.on("submit", (_e, cx) => this.setDue(cx));
      this.box(ask.ID, "Ask anything", (cx) => ask.askPress(this, "ask", cx));
    }
    if (!this.searchBox) {
      this.searchBox = InputState.new({ placeholder: "Search" });
      this.searchBox.on("change", (_e, cx) => this.typedSearch(cx));
      this.searchBox.on("submit", (_e, cx) => this.seek(cx));
    }
    for (const l of lib.needs(this.data)) this.boxFor(l.id);
    if (this.pick) this.boxFor(this.pick);
    if (this.topics.open) this.sayBox(this.topics.open);
    this.projectBox(this.topics.proj);
    if (this.topics.proj?.startsWith("area:")) this.sayBox(lib.onThing("area", this.topics.proj.slice(5)));
    if (this.pick?.startsWith("p:")) this.sayBox(this.pick.slice(2)); // a topic the search found
  }

  /** The box to write in a topic, made once and never while drawing. Its words are kept like a card's. */
  sayBox(name) {
    if (name.startsWith(lib.JOBS)) name = lib.onThing("job", name.slice(lib.JOBS.length));
    const id = `say:${name}`;
    if (name.startsWith(lib.DEC)) return this.findBox(name);
    if (name.startsWith("card:") || name.startsWith(lib.SESSIONPAGE) || this.inputs.has(id)) return;
    const input = InputState.new({ placeholder: "Ask, then Enter. The reply comes here." });
    if (this.savedWords[id]) input.set_value(this.savedWords[id]);
    input.on("submit", (_e, cx) => this.topics.say(name, cx));
    input.on("change", () => this.save());
    this.inputs.set(id, input);
  }

  /** The search box of a project's Decisions page: it draws again as it is typed in. */
  findBox(name) {
    const id = `find:${name}`;
    if (this.inputs.has(id)) return;
    const input = InputState.new({ placeholder: "Search these decisions" });
    if (this.savedWords[id]) input.set_value(this.savedWords[id]);
    input.on("change", (_e, cx) => { this.save(); cx.notify(); });
    this.inputs.set(id, input);
  }

  /** A box made once, on a press or a read and never while drawing; its words are kept like a card's. */
  box(id, placeholder, enter) {
    if (this.inputs.has(id)) return;
    const input = InputState.new({ placeholder });
    if (this.savedWords[id]) input.set_value(this.savedWords[id]);
    if (enter) input.on("submit", (_e, cx) => enter(cx));
    input.on("change", () => this.save());
    this.inputs.set(id, input);
  }

  /** The box on a project's page. An area's line and the topics without a project have none. */
  projectBox(key) {
    if (key && !key.startsWith("area:")) this.box(`box:${key}`, this.alone && !this.own ? "A question or a new topic" : "A question, a task or a new topic", (cx) => this.topics.boxPress(key, "ask", cx));
  }

  /** A timer that also knows what it will do: closing the panel does it at once. */
  later(cx, ms, send) { return Object.assign(cx.timer.after(ms, send), { send }); }

  /** Send in 4 seconds, unless Undo is pressed. */
  hold(key, cx, send, ms = 4000) {
    if (this.holds.has(key)) return;
    this.holds.set(key, this.later(cx, ms, send));
    cx.notify();
  }

  unhold(key, cx) {
    this.holds.get(key)?.cancel();
    this.holds.delete(key);
    for (const [id, x] of this.cardRow.held) if (x.key === key) this.cardRow.taken(id);
    cx.notify();
  }

  /** The words box of one card, if it takes words. */
  boxFor(id) {
    if (this.inputs.has(id)) return;
    const c = lib.card(this.data, id, null), ask = lib.askBox(id);
    if (lib.asksHere(c)) return this.box(ask, "A change or a question about this task", (cx) => { if (this.inputs.get(ask).value().trim()) this.press("discuss", cx); });
    if (c?.asked && !c.words) return this.sayBox(c.asked);
    if (!c?.words) return;
    const input = InputState.new({ placeholder: c.words.placeholder });
    if (this.savedWords[id]) input.set_value(this.savedWords[id]); // what was half typed when the user left
    // Enter on an empty box sends nothing
    input.on("submit", (_e, cx) => {
      if (this.pick !== id) return; // Enter held down: the next card is open already
      if (c.words.id === "send" || input.value().trim()) this.press(BESIDE[c.words.id], cx); // as the button beside it
    });
    input.on("change", () => this.save()); // kept as it is typed, so closing the tab loses none of it
    this.inputs.set(id, input);
  }

  // --- search -----------------------------------------------------------------------------------------------------------

  /** A letter typed: wait a moment, so a word is searched for once and not at each letter. An emptied box ends the search at once. */
  typedSearch(cx) {
    this.searchTimer?.cancel();
    if (!this.searchBox.value().trim()) return this.endSearch(cx);
    this.searchTimer = cx.timer.after(120, (cx) => this.seek(cx));
  }

  seek(cx) {
    this.searchTimer?.cancel();
    const q = this.searchBox.value().trim().toLowerCase();
    if (!q) return this.endSearch(cx);
    if (settingsPage.open(this)) this.views.shaping.shut(cx); // else what is opened from the results is under it
    this.walk = null; // the same
    if (!this.sought) this.back = { pick: this.pick };
    if (q !== this.sought) {
      this.kind = "";
      this.hits = null;
      for (const key of [...this.unfolded.keys()]) if (key.startsWith("found:")) this.unfolded.delete(key);
    }
    if (!this.sought && this.narrow) this.pick = null; // the results, not the card that was open (`back` keeps it)
    this.sought = q;
    this.readPlans(cx);
    this.look(cx);
    cx.notify();
  }

  readPlans(cx) {
    for (const record of lib.planRecords(this.data)) this.plans.load(record, cx);
  }

  /** `restore`: the list and its card come back as they were; a word picked on top starts afresh instead. */
  endSearch(cx, restore = true) {
    this.searchTimer?.cancel();
    if (this.searchBox?.value()) this.searchBox.set_value("");
    const back = this.back;
    if (!this.sought) return;
    this.sought = "";
    this.back = null;
    if (restore && back && back.pick !== this.pick) this.show(back.pick, cx);
    this.settle(cx);
    this.save();
    cx.notify();
  }

  /** Search now. Herdr stops one step that takes about 50 ms, so this is never done while drawing. */
  look(cx) {
    const until = Date.now() + 20;
    this.hits = lib.search(this.data, this.sought, { plan: (record) => this.plans.texts.get(record), open: this.unfolded, kind: this.kind, pick: this.pick, until, topics: this.topics.data });
    if (this.hits.more && cx) this.lookSoon(cx);
  }

  /** Search again in a step of its own, as something it looked through has changed. */
  lookSoon(cx) {
    if (!this.sought) return;
    this.looks?.cancel();
    this.looks = cx.timer.after(1, (cx) => { if (this.sought) { this.look(cx); cx.notify(); } });
  }

  /** The results, where the list was. */
  results() {
    const t = theme();
    const got = this.hits;
    const say = (words) => div().px(10).py(4).text_size(12).text_color(t.dim).child(words);
    const chips = h_flex().flex_wrap().gap(6).px(10).py(6);
    if (got?.chips.length) {
      for (const [name, n] of [["", 0], ...got.chips]) {
        chips.child(this.button(`kind-${name}`, name ? `${name} ${n}` : "All", (cx) => { this.kind = name; this.look(cx); cx.notify(); }, got.kind === name));
      }
    }
    const list = v_flex().id("found").flex_1().min_h(0).overflow_y_scrollbar().track_scroll(this.foundScroll);
    const plans = lib.planRecords(this.data).map((r) => this.plans.texts.get(r));
    const unread = plans.filter((p) => p?.error).length, reading = plans.filter((p) => p?.text === undefined && !p?.error).length;
    if (got?.more) list.child(say("Searching…"));
    if (reading) list.child(say(`Reading ${reading} plan${reading > 1 ? "s" : ""}…`));
    if (unread) list.child(say(`${unread} plan${unread > 1 ? "s" : ""} couldn't be read, so only the summary is searched.`));
    if (got && !got.more && !got.chips.length) list.child(say(`Nothing with "${lib.clip(this.sought, 60)}".`));
    for (const x of got?.entries ?? []) list.child(this.entry(x));
    const box = this.narrow ? v_flex().flex_1() : v_flex().w("44%").max_w(600).flex_none();
    return box.min_w(0).h_full().child(chips).child(list);
  }

  gi(args, timeout = 30000) {
    return exec(`${home()}/.local/bin/gi`, args, { timeout });
  }

  session(args, timeout = 40000) {
    return exec(`${home()}/.local/bin/task-session`, args, { timeout });
  }

  /** needs-me.json in the herdr app folder: {"cards": false} turns the second list (today's cards) off;
   *  {"whosePopup": true} opens the "whose" choices as a popup (off: a row under the picker, which only draws boxes). */
  async settings() {
    try { return JSON.parse((await readTextFile(`${home()}/needs-me.json`)) ?? "{}"); } catch (e) { return {}; }
  }

  /** Does this Mac have no server? Looked up each time, so a changed setting needs no restart. */
  async lookAlone() {
    const text = await readTextFile(`${home()}/${lib.SETTINGS}`).catch(() => null);
    this.alone = lib.alone(text); // one that can't be read is trouble too: the lists go on
    lib.nameList(this.own = lib.ownTasks(text));
    this.page = lib.setting(text, "page");
    this.desk = lib.deskName(text);
    this.inBrowser.on = lib.localPage(text);
    if (this.alone && this.word === "mail") this.word = "topics"; // a view kept from before
    return this.alone;
  }

  async json(args) {
    const r = await this.gi([...args, "--json"]);
    if (r.code !== 0) throw new Error((r.stderr || r.stdout).trim() || `gi ${args[0]} exited ${r.code}`);
    return JSON.parse(r.stdout);
  }

  async board() {
    const r = await this.session(["board"], 40000);
    if (r.code !== 0) throw new Error((r.stderr || r.stdout).trim() || `task-session board exited ${r.code}`);
    return JSON.parse(r.stdout);
  }

  async cards(what = "cards") {
    const r = await this.session([what]);
    if (r.code !== 0) throw new Error((r.stderr || r.stdout).trim() || `task-session ${what} exited ${r.code}`);
    return JSON.parse(r.stdout);
  }

  /** Projects and today's cards in one answer. */
  async glance() {
    const r = await this.session(["projects-at-a-glance", "--json"], 60000); // with Hermes away, both ways to it are tried first
    if (r.code !== 0) throw new Error((r.stderr || r.stdout).trim() || `task-session projects-at-a-glance exited ${r.code}`);
    return JSON.parse(r.stdout);
  }

  /** The agents' lists and today's cards, every 10 s. Todoist's task list is read on its own (refreshBoard), so a slow Todoist never holds these. */
  refresh(cx, force = false) {
    const read = ++this.reads, began = Date.now();
    cx.spawn(async (cx) => {
      try {
        await this.lookAlone();
        const set = await this.settings();
        const on = set.cards !== false;
        this.popup = set.whosePopup === true;
        const names = ["questions", "queue", "status", "cards"], { turn } = this.views;
        const got = await Promise.allSettled([this.json(["questions"]), this.json(["queue"]), this.json(["status"]), this.glance(), this.json(["view"]), this.rail ? this.json(["buttons"]) : null]);
        if (read < this.shown) return;
        this.shown = read;
        const strip = got.pop(), views = got.pop(); // on their own: without them the lists are still whole
        if (turn === this.views.turn) {
          this.views.take(views);
          this.views.takeStrip(strip);
        }
        const data = { questions: null, queue: null, cards: null, board: null, failed: {} };
        got.forEach((r, n) => {
          if (names[n] === "status" && r.status !== "fulfilled") this.status = null; // no Start or Stop on what may be old
          if (names[n] === "cards") {
            this.topics.error = r.status === "fulfilled" ? null : String(r.reason?.message ?? r.reason); // the projects before it stay
            if (r.status === "fulfilled") this.topics.data = r.value;
            const why = this.topics.error ?? r.value.cards_error;
            if (on && why) data.failed.cards = why;
            else if (on) data.cards = r.value.cards;
            if (r.value?.cards?.unsent === 0 && this.notice?.includes("this Mac only")) this.notice = null; // sent since
            return;
          }
          if (r.status === "fulfilled") { if (names[n] === "status") this.status = r.value; else data[names[n]] = r.value; }
          else if (names[n] !== "status") data.failed[names[n]] = String(r.reason?.message ?? r.reason);
        });
        data.status = this.status;
        data.said = this.heard;
        Object.assign(data, this.liveSessions());
        this.data = this.withBoard(data);
        this.began = began;
        this.readAt = Date.now();
        await this.arrived(read, cx);
      } catch (e) {
        this.error = String(e.message ?? e);
      }
      cx.notify();
    });
    this.refreshSaid(cx);
    this.jobs.read(cx, force);
    if (force) { this.topics.readDecided(cx); this.topics.readItems(cx, true); }
    if (force || !this.boardTried || Date.now() - this.boardTried >= 55000) this.refreshBoard(cx); // once a minute, as the Tasks panel does
  }

  /** The lists are here: what is made of them. */
  async arrived(read, cx) {
    this.makeBoxes();
    this.came = lib.shownElsewhere(...this.herd()) ?? this.came; // a session that ended stays named, so the button can say so
    this.save();
    this.error = null;
    this.plans.prune(this.data);
    this.arrive(read, cx);
    this.settle(cx);
    this.plans.read(cx);
    if (!this.topics.decided.has(this.topics.open)) this.topics.readDecided(cx); // a page that came back with the window
    if (this.sought) this.readPlans(cx); // a plan that came in since
    this.lookSoon(cx);
    const c = lib.card(this.data, this.pick, null);
    if (c?.tool === "gi" && c.task && c.task !== this.threadTask) await this.loadThread(c.task);
  }

  /** What was said, both lists. On its own, so a slow reading of the sessions never holds the cards; one that fails is named, the other still shows. */
  refreshSaid(cx) {
    if (this.hearing) return;
    this.hearing = true;
    cx.spawn(async (cx) => {
      const [mine, agents] = await Promise.allSettled([this.cards("messages"), this.json(["messages"])]);
      this.hearing = false;
      const why = (r) => String(r.reason?.message ?? r.reason);
      this.heard = { mine: mine.value ?? null, agents: agents.value ?? null, failed: { ...(mine.reason && { mine: why(mine) }), ...(agents.reason && { agents: why(agents) }) } };
      if (this.data) { this.data = { ...this.data, said: this.heard }; this.makeBoxes(); if (this.wanted?.id.startsWith("m:")) this.arrive(this.reads, cx); this.settle(cx); this.lookSoon(cx); }
      cx.notify();
    });
  }

  /** The last task list read, its age and why the last read failed, put into `data`. */
  withBoard(data) {
    if (this.last) data.board = this.last.board;
    if (this.boardError) data.failed.board = this.boardError;
    if (this.last && this.boardError) data.boardAge = Date.now() - this.last.at;
    return data;
  }

  refreshBoard(cx) {
    this.boardTried = Date.now();
    cx.spawn(async (cx) => {
      if (await this.lookAlone() && !this.own) { this.last = this.boardError = null; return; } // no list to read: All tasks is the agents'
      try {
        const board = await this.board();
        this.last = { board, at: Date.now() };
        this.boardError = null;
        this.closed = new Set([...this.closed].filter((id) => lib.boardTasks(board).some((t) => t.id === id)));
        setShared(BOARD, { board: lib.lean(board), at: this.last.at }); // no long text: for the next time the tab opens
      } catch (e) {
        this.boardError = String(e.message ?? e);
      }
      if (this.data) this.data = this.withBoard({ ...this.data, board: null, failed: Object.fromEntries(Object.entries(this.data.failed).filter(([k]) => k !== "board")) });
      if (this.wanted?.id.startsWith("b:")) this.arrive(this.reads, cx);
      this.views.prepare();
      this.lookSoon(cx);
      cx.notify();
      if (!this.boardError && !this.looking && lib.wantsLook(this.data)) { // no worker to do it: once per reading of the list
        this.looking = true;
        try { if ((await this.gi(["look"], 120000)).code === 0) this.refresh(cx); } catch (e) { /* the next reading tries again */ }
        this.looking = false;
      }
    });
  }

  async loadThread(task) {
    this.threadTask = task;
    try { this.thread = await this.json(["show", task]); } catch (e) { this.thread = null; }
  }

  /** Herdr's tabs and this tab's own id, for "Session: X". */
  herd() {
    if (this.herdrView) return [this.herdrView.spaces, this.herdrView.own];
    if (checking()) return [[], null];
    return [spaces(), panes().find((p) => p.mod === this.mod)?.tab ?? null, ];
  }

  get whose() { // Projects goes by the views' Filter
    if (this.word === "topics") return lib.ALL;
    const p = this.word === "messages" && this.picked;
    return this.previewWhose ?? (p ? pick.whoseOf(this, p) : shared(WHOSE) ?? lib.ALL);
  }

  /** Keep what the list looks like, so it comes back as it was: what, whose (already shared), the picked line, the words half typed. */
  save() {
    this.saveTyped();
    const added = this.added.filter((a) => !this.own || a.bad || !a.done); // on its own list by now: no second copy of the words, as `forget` doesn't reach it
    const now = JSON.stringify({ word: this.word, pick: this.back ? this.back.pick : this.pick, from: this.came, query: this.query, talk: this.talk, topic: this.topics.open, proj: this.topics.proj, mode: this.topics.mode, ...(this.asCards && { cards: true }), ...(this.listSessions && { sessions: true }), ...(this.pickOne && { pickOne: true }), ...(this.rail && { rail: true }), ...(this.rail && Object.keys(this.keptOpen).length && { under: this.keptOpen }), ...(this.views.on && { view: this.views.on }), ...(this.views.draft && { draft: this.views.draft }), ...(this.cardRow.kept && { row: this.cardRow.saved }), ...(this.topics.inside && { inside: true }), ...(this.topics.kept.size && { kept: [...this.topics.kept] }), ...(added.length && { added: added.map(({ checking, ...a }) => (a.id || a.done ? a : { ...a, said: lib.MAYBE, bad: true, done: true })) }), ...(this.unfolded.size && { unfolded: [...this.unfolded].filter(([k]) => !/^(found|steps):/.test(k)) }) });
    if (now !== this.savedView) { this.savedView = now; setShared(VIEW, JSON.parse(now)); }
  }

  /** Only what changed here is put into the kept words and marks: the rest may have been changed by the other copy since. */
  saveTyped() {
    const words = { ...this.savedWords }; // a card whose list isn't read yet has no box, and keeps its words
    for (const [id, input] of this.inputs) {
      if (id.startsWith("w:")) continue; // to a prompt: only as long as it stands there
      const v = input.value(); if (v) words[id] = v; else delete words[id];
    }
    const marks = Object.fromEntries(Object.entries(this.plans.kept()).map(([line, m]) => [line, JSON.stringify(m)]));
    const changed = (was, now) => [...new Set([...Object.keys(was), ...Object.keys(now)])].filter((k) => was[k] !== now[k]);
    const mine = changed(this.savedWords, words), marked = changed(this.savedMarks, marks);
    if (!mine.length && !marked.length) return;
    const kept = shared(lib.TYPED) ?? { n: 0, words: {}, plans: {} }, next = { n: kept.n + 1, words: { ...kept.words }, plans: { ...kept.plans } };
    for (const k of mine) if (k in words) next.words[k] = words[k]; else delete next.words[k];
    for (const k of marked) if (k in marks) next.plans[k] = JSON.parse(marks[k]); else delete next.plans[k];
    this.savedWords = words;
    this.savedMarks = marks;
    if (this.typedN === kept.n) this.typedN = next.n; // else there is still something to take in
    setShared(lib.TYPED, next);
  }

  /** What the other copy typed or marked, put into the boxes here. Never while drawing: a box may have to be made. */
  takeTyped() {
    this.saveTyped(); // what was typed here since
    const kept = shared(lib.TYPED);
    if (!kept || kept.n === this.typedN) return;
    this.typedN = kept.n;
    const lines = new Set([...Object.keys(this.savedMarks), ...Object.keys(kept.plans)].filter((k) => this.savedMarks[k] !== JSON.stringify(kept.plans[k])));
    for (const id of new Set([...Object.keys(this.savedWords), ...Object.keys(kept.words)])) if (this.savedWords[id] !== kept.words[id]) this.inputs.get(id)?.set_value(kept.words[id] ?? "");
    this.savedWords = { ...kept.words };
    for (const line of lines) this.plans.take(line, kept.plans[line]);
    this.savedMarks = Object.fromEntries(Object.entries(kept.plans).map(([line, m]) => [line, JSON.stringify(m)]));
  }

  // --- a card's link, clicked in a chat ---------------------------------------------------------------------------------

  /** link.js left a card's name: taken once, by the tab it brought to the front or opened. */
  takeLink(cx) {
    const link = shared(lib.LINK);
    if (!link || link.at === this.linkAt || !this.takes(link)) return;
    this.linkAt = link.at;
    cx.spawn(async (cx) => {
      await new Promise((go) => cx.timer.after(1, go)); // this may have begun in a draw: it waits a step
      setShared(lib.LINK, null);
      if (Date.now() - link.at < 60000) await this.follow(link, cx); // an old one is from a click nobody saw land
    });
  }

  /** A card's link is for Details where the setting says so. What has no page there comes without a name. */
  takes(link) { return !this.main || !link.name; }

  /** The card of this name under Needs you, if it is open; else what became of it. From a link also a topic, a project (`topic` is null) or a line. `opened`: the click made this tab, which goes first. */
  async follow({ name, opened, topic, key, pick }, cx) {
    const here = this.topics.mark(), was = [...this.topics.trail]; // where the link was pressed, for Back
    const own = opened && panes().find((p) => p.mod === this.mod);
    if (own) run("tab.move", { id: own.tab, index: 1 });
    if (!this.picked || topic !== undefined) this.topics.proj = null; // All projects, where every card that needs the user is; a pick stays
    this.choose("topics", cx);
    this.topics.inside = true;
    if (topic !== undefined) {
      if (key && !this.shows(key)) setShared(WHOSE, lib.ALL);
      return this.topics.show(topic, cx, key);
    }
    if (pick) return this.want(pick, cx);
    let l;
    try {
      const r = await this.session(["linked", name]);
      if (r.code !== 0) throw new Error((r.stderr || r.stdout).trim() || `task-session linked exited ${r.code}`);
      l = JSON.parse(r.stdout);
    } catch (e) {
      this.notice = lib.plain(String(e.message ?? e));
      return cx.notify();
    }
    this.linked = lib.linkWords(l);
    const go = () => (this.linked ? cx.notify() : l.kind && l.kind !== "card" ? this.leadTo(l, cx) : this.want(`c:q:${l.key}`, cx));
    if (!(here.open || here.pick || here.proj !== null) && (!l.kind || this.linked)) return go(); // a card, or nothing to open, from nowhere in particular
    this.topics.trail = was;
    this.topics.visit(go, here);
  }

  /** A link to a topic, a talk, a project or a project's decisions: that page. */
  leadTo(l, cx) {
    if (l.key && !this.shows(l.key)) setShared(WHOSE, lib.ALL);
    const name = l.kind === "topic" ? l.name : l.kind === "talk" ? lib.TALKPAGE + l.id : l.kind === "decision" ? lib.DEC + l.key : null;
    this.topics.linkedLine = l.words ?? null;
    if (l.kind === "talk") this.topics.readTalk(l.id, cx);
    this.topics.show(name, cx, l.key, true);
  }

  copyLink(kind, ids, cx) {
    cx.spawn(async (cx) => {
      const r = await this.session(["url", kind, ...ids, "--copy"]);
      if (r.code !== 0) this.notice = lib.plain((r.stderr || r.stdout).trim() || `task-session url exited ${r.code}`);
      else this.copied = [kind, ...ids].join("\n");
      cx.notify();
    });
  }

  copyButton(kind, ...ids) {
    return this.page && this.button("copy-link", this.copied === [kind, ...ids].join("\n") ? "Copied" : "Copy link", (cx) => this.copyLink(kind, ids, cx));
  }

  want(id, cx) {
    this.wanted = { id, after: this.reads };
    if (this.data && lib.card(this.data, this.wanted.id, null)) this.arrive(this.reads, cx);
    else this.refresh(cx, true); // asked since the last read, or nothing read yet
  }

  /** Open the linked card once a read has it; `read`: which read the list now is. */
  arrive(read, cx) {
    const w = this.wanted;
    if (!w || !this.data) return;
    const c = lib.card(this.data, w.id, null);
    if (c) {
      if (!this.shows(c.project)) setShared(WHOSE, lib.ALL);
      this.open(w.id, cx, true);
      this.lead = { id: w.id };
    } else if (read > w.after && (this.heard || !w.id.startsWith("m:")) && (this.last || this.boardError || !w.id.startsWith("b:"))) { // what was said is read on its own, and so are the tasks
      this.wanted = null;
      this.linked = { words: "That card is open, but it isn't in the list here. Try Refresh." };
    }
    cx.notify();
  }

  showAgain(off, cx) {
    this.linked = null;
    cx.spawn(async (cx) => {
      const r = await this.session(["unsnooze", off]);
      if (r.code !== 0) { this.notice = lib.plain((r.stderr || r.stdout).trim() || `task-session unsnooze exited ${r.code}`); return cx.notify(); }
      if (r.stdout.includes("this Mac only")) this.notice = lib.plain(r.stdout.trim()); // Hermes didn't take it
      await this.follow({ name: off.slice(2) }, cx);
    });
  }

  linkedBar() {
    const t = theme(), { words, off } = this.linked;
    const bar = h_flex().id("linked").flex_wrap().gap(8).items_center().px(10).py(6).border_b(1).border_color(t.accent)
      .child(v_flex().flex_1().min_w(160).children(words.split("\n").map((line) => div().w_full().child(line))));
    if (off) bar.child(this.button("linked-again", lib.BRING_BACK, (cx) => this.showAgain(off, cx), true));
    return bar.child(this.button("linked-ok", "OK", () => { this.linked = null; }));
  }

  /** All tasks is at the right: All projects, under Projects. */
  get allTasks() { return this.word === "topics" && this.topics.allTasks; }
  /** Which list is meant: the word on top, or "tasks" for All tasks. */
  get list() { return this.allTasks ? "tasks" : this.word; }

  /** Picking another word clears the filter (a filter left on by accident hides things). */
  /** `word`: a word on top, or "tasks" for All projects' table of tasks, which is picked like one. `view`: the view pressed there. */
  choose(word, cx, view = "") {
    this.walk = null; // left for a list: a first install's comes back the next time Overview opens
    this.views.on = view;
    this.views.draft = word === "tasks" && !view ? TASKS : null;
    this.views.shaping.shut(cx);
    this.endSearch(cx, false);
    this.notice = this.linked = this.wanted = this.pickGone = null;
    if (word === "tasks" && this.picked) word = "topics"; // the project's page has its tasks
    const tasks = word === "tasks", next = tasks ? "topics" : word;
    if (next !== this.word) { this.talk = lib.TALK; this.menu2 = null; }
    this.topics.look(this.topics.open, cx); // left: what came while it was open was in sight
    if (!this.topics.open && (!this.picked || this.word === "topics")) this.topics.lookOn(this.topics.proj, cx); // a pick under another word: its page wasn't in sight
    if (this.views.there?.work) this.views.there = null;
    this.word = next; this.pick = null; this.topics.open = null; this.topics.trail = [];
    this.views.sync();
    if (tasks) this.topics.proj = null;
    this.projectBox(this.topics.proj); // one picked under another word has none yet
    this.topics.inside = tasks || (next === "topics" && !!this.picked); // narrow: a word on top shows its list, or the picked page
    this.topics.scroll.scroll_to_item(0); // everything and the table of tasks are one list to Herdr, which would keep the other's place
    if (next === "jobs") this.jobs.shared.look(cx);
    this.settle(cx); this.save(); cx.notify();
  }

  /** Is a project's label in the picked "whose"? And its words, "" for all. */
  shows(project) { return lib.visible(lib.place(this.data ?? {}, project), this.whose); }
  get whoseWords() { return this.whose.kind === "all" ? "" : lib.whoseLabel(this.data ?? {}, this.whose); }

  setTalk(more, cx) { this.talk = { ...this.talk, page: 0, ...more }; this.menu2 = null; this.pick = null; this.save(); cx.notify(); }

  // --- Done (waits 4 s, Undo cancels it: as the Tasks panel), the add box -----------------------------------------------

  /** Todoist can't be written to while its list is old: the Tasks panel does the same. */
  get fresh() { return !this.boardError; }

  /** Done on a Todoist task; Close on an agent's, which `gi` also ticks in Todoist (that tick can wait, so an old list doesn't stop it). */
  finish(c, cx, action = "done", value = "-") {
    if (Date.now() - this.movedAt < 500) return; // the second half of a click on the card before
    if (c.board && !this.fresh) { this.notice = `${lib.listAway()}, so nothing is written to it. Refresh first.`; return cx.notify(); }
    if (this.closing.has(c.closes) || this.sentThere(c)) return;
    const go = (cx) => {
      if (this.busy.has(this.keyOf(c))) return void this.closing.set(c.closes, this.later(cx, 500, go)); // another button of this card is still running
      this.closing.delete(c.closes);
      const ref = c.board ? c.task : c.ref;
      if (ref) this.closed.add(ref);
      this.press(action, cx, value, c);
    };
    const inRow = this.cardRow.has(c), timer = this.later(cx, inRow ? globalThis.viewRules.row.MS : 4000, go);
    this.closing.set(c.closes, timer);
    if (inRow) this.cardRow.onwards(c, "answer", "Close", { undo: (cx) => this.undoDone(c, cx), go: (cx) => { timer.cancel(); go(cx); } }, cx);
    cx.notify();
  }

  undoDone(c, cx) {
    this.closing.get(c.closes)?.cancel();
    this.closing.delete(c.closes);
    this.cardRow.taken(c.pick);
    cx.notify();
  }

  setDue(cx) {
    const v = this.dueBox.value().trim();
    if (!lib.DATE.test(v)) { this.notice = lib.WAIT_BAD; return cx.notify(); }
    this.press("set", cx, ["due", v]);
  }

  /** An address from this Mac's settings, read each time; without it the button says the setting's name. */
  async address(name) {
    const found = lib.setting(await readTextFile(`${home()}/${lib.SETTINGS}`), name);
    if (!found) throw new Error(lib.noSetting(name));
    return found;
  }

  async server(cx, url, options, ms) {
    let timer;
    const late = new Promise((_, no) => { timer = cx.timer.after(ms, () => no(new Error("Hermes did not answer"))); });
    try {
      const r = await Promise.race([fetch(url, options), late]);
      return { r, j: await Promise.race([r.json(), late]) };
    } finally {
      timer.cancel();
    }
  }

  /** Post one line to Hermes, which sorts it. Never sent again by itself: after a failure the words go back in the box. */
  addTask(cx, project, box = this.addBox) {
    const text = box.value().trim();
    if (!text) return;
    this.notice = null;
    const item = { text, at: Date.now(), said: "Saving…", ...(project ? { project } : {}) };
    this.added = [item, ...this.added].slice(0, lib.ADDED_SHOWN);
    box.set_value("");
    cx.notify();
    if (this.own) return void this.addOwn(cx, item, project, box);
    cx.spawn(async (cx) => {
      let out = { said: lib.MAYBE, bad: true, done: true }; // unreachable or too slow: the post may still have landed
      let base = null;
      try {
        base = await this.address("dashboard");
      } catch (e) { out = { said: `Not saved: ${e.message}`, bad: true, done: true }; } // nothing was sent
      if (base) try {
        const q = lib.captureRequest(text, base);
        const { r, j } = await this.server(cx, q.url, q.options, 30000);
        out = lib.captureOutcome(r.status, j);
      } catch (e) { /* as above */ }
      Object.assign(item, out);
      if (item.bad && !box.value()) box.set_value(text);
      if (project && out.id) {
        const r = await this.session(["captured", out.id, project], 60000).catch((e) => ({ code: 1, stderr: String(e?.message ?? e) }));
        if (r.code !== 0) Object.assign(item, { said: `Saved. Hermes picks the project: ${lib.plain((r.stderr || r.stdout).trim(), false)}`, bad: true });
      }
      this.save();
      cx.notify();
    });
  }

  /** The same on this Mac's own list, which `items` writes. */
  addOwn(cx, item, project, box) {
    cx.spawn(async (cx) => {
      Object.assign(item, lib.ownOutcome(await exec(`${home()}/.local/bin/items`, lib.ownAdd(item.text, project), { timeout: 60000 }).catch((e) => ({ stderr: String(e?.message ?? e) }))));
      if (item.bad && !box.value()) box.set_value(item.text);
      this.save();
      this.refresh(cx, true);
      cx.notify();
    });
  }

  /** Ask Hermes what became of the lines still being sorted. */
  checkAdded(cx) {
    this.checkedAt = Date.now();
    for (const item of this.added.filter((a) => a.id && !a.done && !a.checking)) {
      item.checking = true;
      cx.spawn(async (cx) => {
        let j = null;
        try {
          const reply = await this.server(cx, lib.captureCheck(item.id, await this.address("dashboard")), undefined, 20000);
          if (reply.r.ok) j = reply.j;
        } catch (e) { /* try again next time */ }
        item.checking = false;
        if (j?.sorted) { Object.assign(item, { said: `✓ ${j.text}`, done: true }); this.refresh(cx, true); }
        else if (Date.now() - item.at >= lib.GIVE_UP) Object.assign(item, { said: j ? lib.LATE : "Couldn't check: look in the Todoist Inbox", done: true });
        this.save();
        cx.notify();
      });
    }
  }

  /** A line added here, with the way to the tasks: pressed, it has been seen and goes. */
  addedLine(a, dash = " · ") {
    const t = theme(), line = h_flex().flex_wrap().gap(8).items_center().w_full().child(div().flex_1().min_w(120).text_size(12).text_color(a.bad ? t.blocked : t.muted).child(`${a.text}${dash}${a.said}`));
    return a.done ? line.child(this.button(`added-${a.at}`, a.bad ? "OK" : "Your tasks ›", (cx) => { this.added = this.added.filter((x) => x !== a); if (a.bad) this.save(); else this.choose("tasks", cx); })) : line;
  }

  /** The Whose button (Filter on Messages): its choices under the words, or shut again. */
  toggleFilter(cx) {
    this.picking = !this.picking;
    if (this.picking && this.popup && !this.pickOne) this.pickWhose(cx);
    cx.notify();
  }

  /** "Whose" as a popup at the pointer (`whosePopup`); otherwise it is a row of the filter. */
  pickWhose(cx) {
    const o = lib.whoseOptions(this.data, this.whose, this.topics.data);
    const n = o.areas.length + o.projects.length + 1;
    openOverlay({ mod: MOD, kind: "popup", at: "pointer", width: 280, height: Math.min(520, 60 + 30 * n + 40), props: { menu: { options: o, current: this.whose } } });
  }

  setWhose(w, cx) {
    setShared(WHOSE, this.pickOne ? pick.fromWhose(this, w) : w);
    this.settle(cx); // an open card that this hides gives way
    this.save();
    cx.notify();
  }

  goSession(cx) {
    const b = lib.sessionButton(...this.herd().slice(0, 1), this.came);
    if (!b.alive) { this.notice = b.ended; cx.notify(); return; }
    this.save(); // the list stays as it is: this tab keeps running, and what was typed is kept
    run("tab.select", { id: b.id });
  }

  /** A task just closed here, until the list is read again. */
  gone(l) { return !!l.ref && this.closed.has(l.ref) && !lib.tickOf(this.data, l.ref) && l.id !== this.pick; } // the open one keeps its place

  /** Projects with nothing picked opens the first line at the right; a card that was answered or closed gives way to the next one. A card that
   *  is open stays open. One with words in its box stays too, so they are seen. */
  settle(cx) {
    pick.check(this);
    this.views.countReds();
    this.numberTab();
    rail.forget(this);
    const led = this.cardRow.settle(cx);
    if (this.data && this.handsOver(this.pick)) { // it is read in Details: only one whose answer is on its way stays, with its Undo
      const c = lib.card(this.data, this.pick, null);
      if (!c || !this.sends(c)) this.pick = null;
    }
    if (this.sought || this.word !== "topics" || !this.data) return; // a result stays open, shown in the list or not
    if (this.topics.allTasks) return this.views.prepare();
    if ((this.topics.proj !== null || this.topics.open) && !this.topics.data) return; // not read yet: what was picked stays
    this.views.prepare();
    if (led) return void (this.order = this.topics.ids());
    if (this.narrow || this.main) { // nothing opens by itself: a card that is gone gives the list back
      if (this.pick && lib.wasRead(this.data, this.pick) && !this.cardOpen()) this.pick = null;
      return;
    }
    const all = this.topics.ids(), ids = all.filter((i) => i === this.pick || lib.opensItself(this.data, i));
    if (this.pick) {
      if (!lib.wasRead(this.data, this.pick)) return;
      const c = lib.card(this.data, this.pick, null);
      if (c && this.shows(c.project)) { if (all.includes(this.pick)) this.order = all; return; }
      if (!c && (this.inputs.get(this.pick)?.value() || this.plans.typed(this.pick))) return;
    }
    const at = this.order.indexOf(this.pick), asks = ids.filter((i) => !/^[ma]:/.test(i)); // what came out or was said comes only where nothing asks
    const after = (list) => (at >= 0 && this.order.slice(at + 1).find((i) => list.includes(i))) || list[0], next = after(asks) || after(ids) || null;
    const moved = this.pick && next;
    const { notice } = this; // what a command said is about what was done, not about the card that opens now
    if (next !== this.pick) this.show(next, cx);
    this.notice = notice;
    if (moved) { this.movedAt = Date.now(); this.reveal = next; } // after an answer the next one may be out of sight
    this.order = all;
  }

  /** `flat`: as under a view. */
  one(flat = false) {
    return lib.oneList(this.data, { flat, whose: this.whose, open: this.unfolded, pick: this.pick, gone: (l) => this.gone(l) });
  }

  /** `alone`: by a link or Undo, and not from the list that is shown. */
  open(id, cx, alone = false) {
    const row = alone ? null : this.cardRow.from; // the list this is opened from
    const asked = lib.askedOn(this.data, this.topics.data, id);
    if (asked) {
      if (asked.key && !this.shows(asked.key)) setShared(WHOSE, lib.ALL); // the search looks past Filter
      this.linked = this.wanted = null;
      return this.topics.toAsked(asked, cx);
    }
    if (this.handsOver(id)) {
      if (!id.startsWith("p:")) return this.toDetails({ pick: id, order: this.sought || this.word !== "topics" ? [] : this.topics.ids(), ...(row && { row }) });
      return this.toDetails({ topic: id.slice(2), key: lib.topicOf(this.topics.data, id.slice(2))?.project ?? "" });
    }
    const prompt = id?.startsWith("w:");
    this.movedAt = prompt ? Date.now() : 0; // the second half of a double-click never lands on a Yes
    this.asked = prompt ? { pick: id, is: (this.data && lib.card(this.data, id, null)?.is) ?? null } : null;
    this.linked = this.wanted = null;
    // a topic the search found, or one an answer of it is in, is looked at as one opened from the list
    const found = id?.startsWith("p:") ? id.slice(2) : id?.startsWith("a:") ? this.topics.data?.answers?.find((a) => a.id === id.slice(2))?.topic : null;
    if (found) this.topics.look(found, cx);
    if (found && id.startsWith("a:")) this.topics.kept.add(`${found}/answers`); // the found answer is not left folded away
    this.show(id, cx);
    this.reveal = this.narrow ? null : id; // a long card above it closes, which can leave it out of sight
    if (this.word === "topics" && !this.sought) this.order = this.topics.ids();
    this.cardRow.begin(row, id);
    this.save();
  }

  /** The next card of a row begins at its top. */
  toTop(id) {
    this.reveal = this.narrow || id === "end" ? null : id;
    this.cardScroll.scroll_to_item(0);
  }

  /** "‹ List": the row is over. */
  leaveRow(cx) { this.show(null, cx); }

  show(id, cx) {
    this.pick = id;
    this.save();
    this.notice = null;
    this.thread = null;
    this.threadTask = null;
    this.snoozing = false;
    this.waitBox?.set_value("");
    this.dueBox?.set_value("");
    this.changing = null;
    this.told = null;
    if (this.data && id) this.boxFor(id);
    this.plans.read(cx);
    const c = lib.card(this.data, id, null);
    cx?.notify();
    if (cx && c?.tool === "gi" && c.task) cx.spawn(async (cx) => { await this.loadThread(c.task); cx.notify(); });
  }

  /** `t`: the draw's theme, where many are made: asking Herdr for it at every button took half of a long plan's draw. */
  button(id, label, onClick, strong, t = theme()) {
    this.placed.push(`${id} ${label}`);
    return div().id(id).px(10).py(3).rounded(6).border(1).border_color(strong ? t.accent : t.border)
      .text_size(12).text_color(t.foreground).cursor_pointer().hover((s) => s.bg(t.raised)).child(label)
      .on_click((e, cx) => {
        if (e?.click_count > 1) return; // a double-click must not press twice
        this.notice = null; // an old error goes with the next thing done; one that fails says its own
        this.looked(cx);
        onClick(cx);
        cx.notify();
      });
  }

  /** A question is its own; one task is one key, whichever line it was opened from: Todoist's own, today's card, or the agent's. */
  keyOf(c) { return c.key ?? c.ref ?? c.task ?? c.pick; }

  /** Run one command for the picked card, on the program it came from; both lists come back as they are afterwards. */
  press(action, cx, value, given, waited = !!given) {
    if (!given && Date.now() - this.movedAt < 500) return; // the second half of a click on the card before
    const c = given ?? lib.card(this.data, this.pick, null);
    if (!c) return;
    const key = this.keyOf(c), here = () => this.pick === c.pick; // the user may be on another card when this one's command ends
    if (this.busy.has(key) || this.holds.has(key) || this.sentThere(c)) return;
    this.looked(cx); // Enter in a box too
    if (c.tool === "window" && action === "enough") { this.putAway(c); this.inputs.delete(c.pick); return this.watchSessions(cx); }
    if (c.board && action !== "done" && !this.fresh) { this.notice = `${lib.listAway()}, so nothing is written to it. Refresh first.`; return cx.notify(); }
    const input = action === "set" ? this.dueBox : action === "wait" ? this.waitBox : this.inputs.get(action === "discuss" && c.taskCard ? lib.askBox(c.pick) : c.pick);
    const words = value ?? (action === "discuss" && !c.taskCard ? this.plans.feedback(c) : undefined) ?? input?.value(); // a plan's notes go with its box
    const args = lib.command(action, c, words);
    if (!args) { this.notice = action === "wait" ? lib.WAIT_BAD : "Type something first."; cx.notify(); return; }
    const typed = input?.value();
    const bad = (why) => { this.notice = here() ? lib.plain(why) : `“${lib.clip(c.title, 60)}”: ${lib.plain(why, false)}`; };
    const inRow = !waited && ["answer", "approve", "discuss", "snooze"].includes(action) && this.cardRow.has(c);
    const pressed = Date.now();
    const send = (cx) => {
    this.cardRow.out(c.pick);
    if (c.tool === "window" && Date.now() - pressed > 20000) { // the Mac slept through its seconds of Undo
      this.holds.delete(key);
      bad("Nothing was pressed: this Mac slept in between. Press again.");
      return void cx.notify();
    }
    if (this.busy.has(key)) return void this.holds.set(key, this.later(cx, 500, send)); // another button of this card is still running
    this.holds.delete(key);
    this.busy.set(key, args[0]);
    if (here()) { this.notice = null; this.snoozing = false; this.changing = null; this.told = null; }
    cx.notify();
    cx.spawn(async (cx) => {
      const ref = c.board ? c.task : c.ref;
      try {
        // `hc send` may wait 200 s for the desk; Pause waits for the session to write its line, the front desk for a free turn
        const r = await (c.tool === "gi" ? this.gi(args, 60000) : this.session(args, ["pause", "desk", "unattended"].includes(action) ? 300000 : action === "not-right" || action === "discuss" ? 220000 : 90000));
        const why = r.code !== 0 ? (r.stderr || r.stdout).trim() || `${c.tool} ${args[0]} exited ${r.code}` : undefined;
        const named = this.cardRow.ended(c.pick, why && lib.plain(why)); // the row's strip says it
        if (r.code === 0 && c.tool === "window") this.putAway(c);
        if (r.code !== 0) named || bad(why);
        // tasks share the boxes for a date. A button that sends no words leaves what was typed for Discuss
        else if (input && input.value() === typed && (here() || input !== this.waitBox && input !== this.dueBox) && !["pause", "desk", "unattended"].includes(action)) input.set_value("");
        if (r.code === 0 && c.record && (action === "answer" || action === "discuss")) { this.plans.forget(c.pick); this.save(); }
        if (r.code === 0 && ["not-right", "pause", "desk", "unattended", "request"].includes(action)) this.told = { pick: c.pick, words: r.stdout.trim() };
        if (r.code === 0 && action === "snooze" && r.stdout.includes("this Mac only")) bad(r.stdout.trim()); // Hermes didn't take it
        if (r.code !== 0) this.closed.delete(ref);
      } catch (e) {
        const why = String(e.message ?? e);
        if (!this.cardRow.ended(c.pick, lib.plain(why))) bad(why);
        this.closed.delete(ref);
      }
      this.busy.delete(key);
      if (c.tool === "window") this.readPrompts(cx);
      this.refresh(cx, !!c.board || !!c.taskCard || ["start", "alone", "pause", "desk", "unattended", "request", "wait"].includes(action)); // a started task shows so under All tasks too
    });
    };
    // an answer is held back, as Done is; one that already waited (`given`) isn't held twice
    if (inRow) {
      this.hold(key, cx, send, globalThis.viewRules.row.MS);
      const timer = this.holds.get(key), what = action === "approve" ? "answer" : action;
      const said = action === "approve" ? "Approve" : what === "snooze" ? lib.SNOOZES.find(([, v]) => v === words)?.[0] ?? words : c.answers?.find((a) => a.value === words)?.label ?? lib.clip(words.trim().split("\n")[0], 60);
      return this.cardRow.onwards(c, what, said, { undo: (cx) => this.unhold(key, cx), go: (cx) => { timer.cancel(); send(cx); } }, cx);
    }
    if (!waited && ["answer", "approve"].includes(action)) return this.hold(key, cx, send);
    send(cx);
  }

  /** A button that waits 4 s, and is Undo until then, as in the Tasks panel. */
  closer(c, id, label, action, value, strong = true) {
    const waiting = this.closing.has(c.closes);
    return this.button(id, waiting ? "Undo (closing in a moment)" : label, (cx) => (waiting ? this.undoDone(c, cx) : this.finish(c, cx, action, value)), waiting || strong);
  }

  dot(name) {
    if (name === "orange") return div().w(9).h(9).rounded(5).flex_none().bg(ORANGE);
    if (name === "ring") return div().w(9).h(9).rounded(5).flex_none().border(1).border_color(theme().dim); // asks for nothing
    return div().w(9).h(9).rounded(5).flex_none().bg(theme()[DOT[name]] ?? theme().dim);
  }

  mark(round, who) {
    const t = theme();
    return div().w(lib.COLS.mark).flex_none().child(div().w(9).h(9).flex_none().rounded(round ? 5 : 2).bg(who ? t.muted : t.dim));
  }

  /** A column's cell. In a narrow window they give way, all lines alike, before the title does. */
  cell(width, text, color) {
    if (!text) return div().w(width).min_w(0); // a long list is close to what Herdr lets a draw take
    return div().w(width).min_w(0).pr(8).truncate().text_size(12).text_color(color).child(text);
  }

  top() {
    const t = theme();
    const n = this.data ? lib.counts(this.data) : null; // Projects' number: all of them, whatever Messages is filtered to
    const bar = h_flex().flex_wrap().gap(6).items_center().px(10).pt(8).pb(4);
    for (const [key, label] of this.railed ? [] : lib.words(this.listSessions)) {
      if (this.alone && key === "mail") continue;
      const on = !this.sought && this.word === key;
      const text = key === "topics" && n ? `${label} ${lib.needsLabel(this.data)}` : key === "messages" ? label + ask.newWords(this.data) : key === "mail" ? this.mail.label : key === "sessions" && this.allSessions.waits ? `${label} ${this.allSessions.waits}` : label; // only what waits for the user has a number
      const b = h_flex().id(`w-${key}`).gap(5).px(12).py(4).rounded(6).cursor_pointer().text_size(13).font_semibold()
        .bg(on ? t.selected : t.background).text_color(on ? t.foreground : t.muted).hover((s) => s.bg(t.raised)).child(text)
        .on_click((_e, cx) => this.choose(key, cx));
      const failed = key === "jobs" && this.jobs.failed();
      if (failed) b.child(div().text_color(t.blocked).child(String(failed)));
      bar.child(b);
    }
    const mail = this.word === "mail"; // mail belongs to no project, and has its own line for what is snoozed
    if (n?.snoozed && this.allTasks) bar.child(div().pl(6).text_size(12).text_color(t.dim).child(`${n.snoozed} snoozed, not counted`));
    bar.child(div().flex_1());
    if (this.data && this.word === "messages" && !this.sought) { // a search looks everywhere; Projects has the views' own Filter
      const hides = lib.hiding(this.data, this.word, this.picked ? lib.ALL : this.whose, this.query, this.talk);
      const b = this.button("filter", hides ? `Filter: ${lib.clip(hides, 40)} ▾` : "Filter ▾", (cx) => this.toggleFilter(cx), !!hides);
      bar.child(hides ? b.text_color(t.accent).font_semibold() : b);
    }
    bar.child(this.button("refresh", "Refresh", (cx) => { this.refresh(cx, true); this.mail.refresh(cx); if (settingsPage.open(this)) settingsPage.read(this, cx); }));
    if (!this.railed && this.desk) bar.child(this.button("front-desk", this.desk, (cx) => this.openDesk(cx)));
    if (!this.railed) bar.child(this.button("gear", "⚙ Settings", (cx) => settingsPage.press(this, cx), settingsPage.open(this)));
    const s = !this.column && lib.sessionButton(this.herd()[0], this.came); // the column stands beside the sessions: nothing to go back to
    if (s) bar.child(this.button("session", s.label, (cx) => this.goSession(cx), s.alive));
    if (this.searchBox) {
      bar.child(div().id("search").w(220).border(1).border_color(this.sought ? t.accent : t.border).rounded(6).px(8).py(2).child(Input.new(this.searchBox))
        .on_key_down((e, cx) => { if (e.keystroke === "escape") this.endSearch(cx); }));
    }
    const about = div().w_full().min_w(0).px(10).pb(6).text_size(11.5).text_color(t.dim).child(this.sought ? `Everywhere${this.alone ? "" : " but Mail"}: tasks, questions, plans, messages and finished work. Esc clears.` : lib.ABOUT[this.list]);
    const own = settingsPage.open(this) || walk.open(this); // a screen of its own: nothing of the lists stands over it
    const under = own || this.word === "jobs" ? null : pick.line(this); // jobs are of no project
    const all = v_flex().border_b(1).border_color(t.border).child(bar);
    if (under) all.child(under);
    if (!own && !this.sought) newsLine(this, all);
    return own ? all.pb(2) : all.child(about);
  }

  /** The "whose" choices as buttons: All, then areas, then projects. Used in the row under the picker and in the popup. */
  choices(o, current, pick, wrap) {
    const t = theme();
    const on = (c) => current.kind === c.kind && current.value === c.value;
    const one = (id, c, label) => this.button(id, label, (cx) => pick(c, cx), on(c));
    const group = (name, items) => items.length && wrap(name, items.map((c) => one(`whose-${c.kind}-${c.value}`, c, c.label)));
    return [wrap("", [one("whose-all", lib.ALL, "All")]), group("Areas", o.areas), group("Projects", o.projects)].filter(Boolean);
  }

  whoseRow() {
    const t = theme();
    const row = v_flex().gap(4).px(10).py(6).border_b(1).border_color(t.border).bg(t.surface);
    if (this.popup && !this.pickOne) return row.child(h_flex().child(this.button("whose", `Whose: ${lib.whoseLabel(this.data, this.whose)} ▾`, (cx) => this.pickWhose(cx), this.whose.kind !== "all")));
    const wrap = (name, buttons) => h_flex().flex_wrap().gap(6).items_center().child(div().w(60).flex_none().text_size(11.5).text_color(t.dim).child(name)).children(buttons);
    for (const r of this.choices(lib.whoseOptions(this.data, this.whose, this.topics.data), this.whose, (c, cx) => this.setWhose(c, cx), wrap)) row.child(r);
    return row;
  }

  drawMenu() {
    const t = theme();
    const { options, current } = this.menu;
    const pick = (c) => { setShared(WHOSE, c); const o = props()?.overlay; if (o != null) closeOverlay(o); };
    const box = v_flex().id("menu").size_full().overflow_y_scrollbar().gap(6).p(10).bg(t.surface).text_color(t.foreground);
    const wrap = (name, buttons) => v_flex().gap(4).child(name ? div().text_size(11.5).text_color(t.dim).child(name) : div()).child(h_flex().flex_wrap().gap(6).children(buttons));
    for (const r of this.choices(options, current, (c) => pick(c), wrap)) box.child(r);
    return box;
  }

  workerStrip() {
    const t = theme();
    const mix = this.views.worked;
    const w = lib.worker(this.status, Date.now(), mix, this.data.queue);
    const row = h_flex().flex_wrap().gap(8).items_center().px(10).py(5).border_b(1).border_color(t.border);
    row.child(this.dot(w.running ? "green" : "grey"));
    row.child(div().flex_1().min_w(120).truncate().text_size(12).text_color(t.muted).child(w.text));
    if (this.status?.lines?.length) row.child(this.button("said", this.said ? "Hide" : "What it did", (cx) => { this.said = !this.said; cx.notify(); }, this.said));
    if (w.running) row.child(this.button("stop", this.busy.get("worker") === "stop" ? "Stopping…" : "Stop", (cx) => this.busyStop(cx)));
    if (w.start) {
      row.child(this.button("with", `with ${mix.agent ?? "each task's own agent"} ▾`, (cx) => { this.choosingAgent = !this.choosingAgent; cx.notify(); }, this.choosingAgent));
      row.child(this.button("start", this.busy.get("worker") === "start" ? "Starting…" : "Start", (cx) => { this.said = true; this.act(lib.startArgs(mix), cx); }, true));
    }
    const box = v_flex().child(row);
    if (w.start && this.choosingAgent) {
      const pick = h_flex().flex_wrap().gap(6).items_center().px(10).py(6).border_b(1).border_color(t.border).bg(t.surface).child(div().w(90).flex_none().text_size(11.5).text_color(t.dim).child("Work it with"));
      for (const o of lib.agentChoices(this.status)) pick.child(this.button(`with-${o.value ?? ""}`, o.label, (cx) => { this.choosingAgent = false; this.views.shaping.agent(o.value, cx); }, o.value === mix.agent));
      box.child(pick);
    }
    if (this.said && this.status?.lines?.length) {
      const lines = v_flex().id("said-lines").max_h(200).overflow_y_scroll().gap(1).px(10).py(6).border_b(1).border_color(t.border).bg(t.surface);
      for (const l of this.status.lines) lines.child(div().w_full().min_w(0).text_size(12).text_color(t.muted).child(lib.clip(l, 300)));
      box.child(lines);
    }
    return box;
  }

  busyStop(cx) { this.act(["stop"], cx); }

  /** One `gi` command that isn't about a card; its refusal shows in its own words. */
  act(args, cx) {
    if (this.busy.has("worker")) return;
    this.busy.set("worker", args[0]);
    this.notice = null;
    cx.notify();
    cx.spawn(async (cx) => {
      try {
        const r = await this.gi(args, 60000);
        if (r.code !== 0) this.notice = lib.plain((r.stderr || r.stdout).trim() || `gi ${args[0]} exited ${r.code}`);
      } catch (e) {
        this.notice = lib.plain(e.message ?? e);
      }
      this.busy.delete("worker");
      this.refresh(cx);
    });
  }

  /** Messages' lines. */
  messages() { return pick.messages(this, lib.messagesOf(this.data, this.talk, this.whose)); }

  // --- All tasks (All projects' table of tasks) -----------------------------------------------------------------------

  /** All projects' views. */
  halves() { return this.views.row(); }

  /** What stays above All tasks: the worker's line and the columns' names. */
  taskHead(box) {
    box.child(this.workerStrip());
    if (!this.narrow && !this.asCards) box.child(this.columns(true)); // cards have no columns: the view's order sorts them
  }

  /** Is a line one of the table's: in Whose, in the view's project or area, and not just closed? */
  taskKeep(shape = this.views.shape) {
    const mine = keeps(shape, this.views.projects(), this.data);
    return (l) => lib.visible(l, this.whose) && mine(l) && !(l.ref && this.closed.has(l.ref) && !lib.tickOf(this.data, l.ref));
  }

  /** All tasks' lines, into `box`: the open one's card stands under its line. */
  taskRows(box) {
    const t = theme();
    const got = lib.taskList(this.data, this.query, { keep: this.taskKeep(), open: this.unfolded, pick: this.pick });
    if (this.pick && !lib.card(this.data, this.pick, null) && (this.inputs.get(this.pick)?.value() || this.plans.typed(this.pick))) {
      box.child(this.goneCard(v_flex().id("card").mx(10).my(3).gap(8).p(10).border(1).border_color(t.border).rounded(6)));
    }
    const say = (words) => div().w_full().px(10).py(6).text_size(12).text_color(t.dim).child(words);
    const narrowed = lib.filterOf(this.query, "context") !== undefined || lib.filterOf(this.query, "minutes") !== undefined;
    if (!got.groups.length) box.child(say(narrowed ? "No task fits. Try more time." : lib.emptyWords("tasks", this.whoseWords)));
    const topics = !got.groups.length && this.views.topicsInstead();
    if (topics) box.child(topics);
    for (const g of got.groups) {
      if (g.name) box.child(div().w_full().px(10).pt(8).pb(2).text_size(11.5).font_semibold().text_color(t.dim).child(`${g.name} · ${g.n}`));
      for (const r of g.rows) {
        this.placed.push(r.id);
        const on = this.pick === r.id, shut = (cx) => (on ? this.show(null, cx) : this.open(r.id, cx)); // as a line: a second press shuts it
        const card = this.asCards && this.entryCard({ id: r.id, dot: r.dot, title: r.title, sub: [r.project, r.what].filter(Boolean).join(" · "), right: r.deadline || r.when }, on, shut);
        box.child(card || this.row(r, true));
        const c = this.pick === r.id && lib.card(this.data, r.id, this.thread);
        if (c) box.child(this.cardBox(c, true));
      }
    }
    if (got.more) box.child(this.entry(got.more));
    if (got.unplaced) box.child(say(lib.unplacedWords(this.query, got.unplaced)));
    return box;
  }

  /** The names over the columns. Over tasks, a click on one sorts by it. */
  columns(tasks) {
    const t = theme(), talk = !tasks;
    const col = (key, text, cell = this.cell(lib.COLS[key], text, t.dim)) => {
      const sort = lib.COLUMN_SORT[key];
      if (!tasks || !this.data.board) return cell;
      if (this.query.sort === sort) cell.text_color(t.accent).font_semibold();
      return cell.id(`col-${key}`).cursor_pointer().hover((s) => s.text_color(t.foreground)).on_click((_e, cx) => this.views.put({ ...this.views.shape, order: sort }, cx));
    };
    const head = h_flex().w_full().items_center().px(10).py(4).border_b(1).border_color(t.border)
      .child(div().w(lib.COLS.mark).flex_none())
      .child(col("who", tasks ? "Agent" : "From → to"))
      .child(col("title", "What", div().flex_1().min_w(120).text_size(12).text_color(t.dim).child("What")))
      .child(col("project", "Project"))
      .child(col("what", "State"))
      .child(col("when", talk ? "Said" : "Due"));
    if (tasks) head.child(col("deadline", "Deadline"));
    return head;
  }

  /** Messages: "With you / Between agents, from or to anyone, newest first", and the pages. */
  talkRow(page) {
    const t = theme();
    const say = (x) => div().text_size(12).text_color(t.dim).child(x);
    const bar = () => h_flex().gap(6).items_center().flex_wrap().px(10).py(6).border_b(1).border_color(t.border);
    const { agents, who } = this.talk, open = this.menu2?.kind === "who";
    const row = bar().child(this.button("talk-you", "With you", (cx) => this.setTalk({ agents: false, who: "" }, cx), !agents))
      .child(this.button("talk-agents", "Between agents", (cx) => this.setTalk({ agents: true, who: "" }, cx), agents))
      .child(say("from or to")).child(this.button("talk-who", `${who ? lib.clip(who, 40) : "anyone"} ▾`, (cx) => { this.menu2 = open ? null : { kind: "who" }; cx.notify(); }, open || !!who))
      .child(say("newest first")).child(div().flex_1());
    if (page.words) row.child(say(page.words));
    if (page.newer !== null) row.child(this.button("talk-newer", "Newer", (cx) => this.setTalk({ page: page.newer }, cx)));
    if (page.older !== null) row.child(this.button("talk-older", "Older", (cx) => this.setTalk({ page: page.older }, cx)));
    if (!open) return row;
    const names = bar().bg(t.surface).child(this.button("who-", "anyone", (cx) => this.setTalk({ who: "" }, cx), !who));
    for (const n of lib.talkers(this.data, this.talk)) names.child(this.button(`who-${n}`, lib.clip(n, 40), (cx) => this.setTalk({ who: n }, cx), n === who));
    return v_flex().child(row).child(names);
  }

  addRow() {
    if (this.alone && !this.own) return div();
    const t = theme();
    const box = v_flex().w_full().gap(4).px(10).py(6).border_t(1).border_color(t.border);
    for (const a of this.added) box.child(this.addedLine(a, " — "));
    if (this.addBox) box.child(h_flex().gap(6).items_center().child(div().flex_1().min_w(0).border(1).border_color(t.border).rounded(6).px(8).py(2).child(Input.new(this.addBox)))
      .child(this.button("add", "Add", (cx) => this.addTask(cx), true)));
    return box;
  }

  /** One thing of `lib.oneList`. A long list is close to what Herdr lets a draw take, so each is a few boxes. */
  entry(x) {
    const t = theme();
    this.placed.push(x.row?.id ?? x.sect ?? x.more ?? x.fold ?? x.off?.id);
    if (x.row) {
      this.rows++;
      const r = x.row, mine = this.pick === r.id, on = mine || this.there?.pick === r.id, closing = this.closing.has(r.closes);
      const full = mine && !this.sought && this.word === "topics" && lib.card(this.data, r.id, this.thread);
      if (full) return this.cardBox(full); // it opens in its place
      const card = this.asCards && !this.sought && this.entryCard(r, on);
      if (card) return card;
      const title = div().min_w(0).text_size(13).font_semibold().text_color(t.foreground).child(r.title);
      if (r.note) title.w_full().line_height("18px").max_h(36).overflow_hidden(); else title.truncate(); // what is asked: two rows at most
      const right = div().truncate().text_size(12).text_color(r.late ? t.blocked : t.dim).child(closing ? "closing…" : r.right);
      const line = h_flex().id(`row-${r.id}`).gap(8).items_center().px(10).py(5).cursor_pointer().bg(on ? t.selected : t.background)
        .hover((s) => s.bg(on ? t.selected : t.raised))
        .child(this.dot(r.dot));
      const sub = r.sub && div().w_full().min_w(0).truncate().text_size(12).text_color(t.muted).child(r.sub); // a view's "last result"
      // narrow: beside a title the project's name took so much that the title ran to many lines
      if (r.note && !closing) line.child(v_flex().flex_1().min_w(0).child(title).children(sub ? [sub] : []).child(div().w_full().min_w(0).truncate().text_size(12).text_color(t.dim).child(r.note)));
      else if (this.narrow) line.child(v_flex().flex_1().min_w(0).child(title).children(sub ? [sub] : []).child(right.min_w(0)));
      else line.child(sub ? v_flex().flex_1().min_w(0).child(title).child(sub) : title.flex_1()).child(right.flex_none().max_w(220));
      return line
        .on_click((e, cx) => { if (!(e?.click_count > 1)) this.open(r.id, cx); });
    }
    if (x.sect) return h_flex().gap(8).items_center().px(10).pt(x.big ? 14 : 8).pb(2).border_t(x.big ? 1 : 0).border_color(t.border)
      .child(div().flex_1().min_w(0).truncate().text_size(11.5).font_semibold().text_color(t.dim).child(x.sect))
      .child(div().flex_none().text_size(11.5).text_color(t.dim).child(String(x.n)));
    if (x.off) return h_flex().gap(8).items_center().px(10).py(4)
      .child(this.dot("ring"))
      .child(div().flex_1().min_w(0).truncate().text_size(13).text_color(t.muted).child(x.off.title))
      .child(div().flex_none().text_size(12).text_color(t.dim).child(x.off.until))
      .child(this.button(`show-${x.off.id}`, this.busy.has(x.off.id) ? "Working…" : lib.BRING_BACK, (cx) => this.showAgain(x.off.id, cx), true));
    const key = x.more ?? x.fold;
    if (x.more || x.open) this.openHere?.add(key);
    const words = x.more ? x.words : `${x.open ? "▾" : "▸"} ${x.name} · ${x.n}${x.tail ? `, ${x.tail}` : ""}`;
    return div().id(`${x.back ? "newer" : x.more ? "more" : "fold"}-${key}`).w_full().min_w(0).px(10).py(5).cursor_pointer().text_size(12).text_color(x.more ? t.accent : t.muted)
      .hover((s) => s.text_color(t.foreground)).child(words)
      .on_click((e, cx) => {
        if (e?.click_count > 1) return;
        const to = x.more ? x.to : x.open ? null : lib.OPEN_STEP;
        this.unfold(key, to, x.rows ?? Math.min(to, x.n ?? to), cx);
      });
  }

  /** `to`: how much of it shows, or null to fold it; `rows`: the lines that come with it. */
  unfold(key, to, rows, cx) {
    if (to !== null) this.makeRoom(key, rows);
    if (to === null) this.unfolded.delete(key); else this.unfolded.set(key, to);
    if (this.sought) this.look(cx);
    this.save();
    this.views.prepare();
    cx.notify();
  }

  /** `more` lines come: if that is more than a draw has time for, what else is unfolded on this page folds, but never a question. */
  makeRoom(key, more) {
    if (this.rows + more <= lib.ROWS_MOST) return;
    for (const k of this.openHere) if (!key.endsWith(k) && !(k === "finished" && key.startsWith("fin:")) && !k.startsWith("group:")) this.unfolded.delete(k);
  }

  showAgain(id, cx) {
    if (this.busy.has(id)) return;
    this.busy.set(id, "unsnooze");
    this.notice = null;
    cx.spawn(async (cx) => {
      try {
        const r = await this.session(["unsnooze", id]);
        if (r.code !== 0 || r.stdout.includes("this Mac only")) this.notice = lib.plain((r.stderr || r.stdout).trim() || `task-session unsnooze exited ${r.code}`);
      } catch (e) {
        this.notice = lib.plain(e.message ?? e);
      }
      this.busy.delete(id);
      this.refresh(cx, true);
    });
  }

  /** Messages: its lines in columns. */
  table() {
    const t = theme();
    const { rest, quiet } = lib.quietApart(this.data, this.messages());
    const page = lib.pageOf(globalThis.viewRules.talkHeads(rest), this.talk.page);
    const rows = page.rows.map((m) => lib.messageLine(this.data, m));
    const list = v_flex().id("rows").flex_1().min_h(0).overflow_y_scrollbar().track_scroll(this.listScroll);
    if (quiet.length) {
      const key = "answers:quiet", most = this.unfolded.get(key) ?? 0;
      list.child(this.entry({ fold: key, name: "Your answers", n: quiet.length, open: !!most }));
      for (const m of quiet.slice(0, most)) list.child(this.row(lib.messageLine(this.data, m)));
      if (most && quiet.length > most) list.child(this.entry({ more: key, words: `${quiet.length - most} more`, to: most + lib.OPEN_STEP }));
    }
    if (!rows.length && !this.data.said) list.child(div().p(14).text_size(13).text_color(t.dim).child("Loading…"));
    else if (!rows.length && !quiet.length && !lib.saidFailed(this.data)) list.child(div().p(14).text_size(13).text_color(t.dim).child(lib.emptyWords("messages", this.whoseWords)));
    let under = ask.UNDER_MOST;
    for (const r of rows) {
      list.child(this.row(r));
      if (r.under && (!r.under.reply || under-- > 0)) list.child(ask.underRow(this, r));
    }
    const box = v_flex().flex_1().min_w(0).size_full().child(ask.askRow(this)).child(this.talkRow(page));
    if (!this.narrow) box.child(this.columns(false));
    return box.child(list);
  }

  /** A line in columns: a message's, or a task's, which has its deadline beside the date. A second press on an open task shuts it. */
  row(r, tasks = false) {
    const t = theme();
    const on = this.pick === r.id || this.there?.pick === r.id;
    const press = (e, cx) => {
      if (e?.click_count > 1) return;
      if (tasks && this.pick === r.id) { this.show(null, cx); return; }
      this.open(r.id, cx);
    };
    const unread = r.fresh ? [div().flex_none().w(8).h(8).rounded(4).bg(t.accent)] : []; // a talk with a reply not read yet
    if (this.narrow) { // mark, title and date; a message keeps who it is from under its title
      const words = v_flex().flex_1().min_w(0).child(div().min_w(0).truncate().text_size(13).font_semibold().text_color(t.foreground).child(r.title));
      const under = !tasks && [r.who, this.closing.has(r.closes) ? "closing…" : r.what].filter(Boolean).join(" · ");
      if (under) words.child(div().min_w(0).truncate().text_size(12).text_color(r.needs ? t.blocked : t.muted).child(under));
      const date = r.when || r.deadline;
      const line = h_flex().id(`row-${r.id}`).w_full().gap(6).items_center().px(10).py(5).cursor_pointer().bg(on ? t.selected : t.background)
        .hover((s) => s.bg(on ? t.selected : t.raised))
        .child(r.mark ? this.mark(r.mark === "person", r.who) : div().w(lib.COLS.mark).flex_none().child(this.dot(r.dot)))
        .children(unread).child(words);
      if (date) line.child(div().flex_none().text_size(12).text_color(date.endsWith("late") ? t.blocked : t.dim).child(date));
      return line.on_click(press);
    }
    return (h_flex().id(`row-${r.id}`).w_full().items_center().px(10).py(5).cursor_pointer().bg(on ? t.selected : t.background)
        .hover((s) => s.bg(on ? t.selected : t.raised))
        .child(r.mark ? this.mark(r.mark === "person", r.who) : div().w(lib.COLS.mark).flex_none().child(this.dot(r.dot)))
        .child(this.cell(lib.COLS.who, r.who, t.muted))
        .children(unread).child(div().flex_1().min_w(120).truncate().text_size(13).font_semibold().text_color(t.foreground).child(r.title))
        .child(this.cell(lib.COLS.project, r.project, t.muted))
        .child(this.cell(lib.COLS.what, this.closing.has(r.closes) ? "closing…" : r.what, r.needs ? t.blocked : t.muted))
        .child(this.cell(lib.COLS.when + (tasks && !r.deadline ? lib.COLS.deadline : 0), r.when, t.dim))
        .children(tasks && r.deadline ? [this.cell(lib.COLS.deadline, r.deadline, r.deadline.endsWith("late") ? t.blocked : t.dim)] : [])
        .on_click(press));
  }

  drawCard() {
    const t = theme();
    const one = !!this.sought; // there the card has the wide side; beside columns it keeps its 400 px
    const framed = (el) => {
      el.border_color(t.border).bg(t.surface);
      if (this.narrow) return el.flex_1().min_w(0);
      el.border_l(1);
      return one ? el.flex_1().min_w(0) : el.w(400).flex_none();
    };
    const side = framed(v_flex().id("card").h_full().min_h(0).overflow_y_scrollbar().track_scroll(this.cardScroll).gap(8).p(12));
    if (this.sought && /^[pa]:/.test(this.pick ?? "")) {
      const list = kidsOf(), id = this.pick.slice(2);
      if (this.pick.startsWith("p:")) this.topics.one(list, id, false, undefined, this.cardScroll);
      else this.topics.answer(list, id, this.cardScroll);
      return framed(v_flex().id("card").h_full().min_h(0).overflow_y_scrollbar().track_scroll(this.cardScroll).gap(4).pb(12)).children(list.kids);
    }
    const c = this.pick && lib.card(this.data, this.pick, this.thread);
    const hidden = c && !this.sought && this.word === "messages" && !this.messages().some((l) => l.id === this.pick);
    if (!this.pick || hidden) return side.child(div().text_size(12.5).text_color(t.dim).child("Pick a line to see it here."));
    if (!c) return this.goneCard(side);
    const bar = this.planBar(c);
    if (!bar) return this.fillCard(side, c, side, true);
    // a plan's button stays in sight under its text
    const body = v_flex().id("card").flex_1().min_h(0).overflow_y_scrollbar().track_scroll(this.cardScroll).gap(8).p(12);
    return framed(v_flex().h_full().min_h(0)).child(this.fillCard(body, c, body, true)).child(bar);
  }

  /** The picked card is gone: what was typed on it stays in sight until it is forgotten. */
  goneCard(side) {
    const t = theme();
    side.child(div().text_size(12.5).text_color(t.dim).child("That one is gone: it was answered or closed."));
    const typed = [this.inputs.get(this.pick)?.value(), this.plans.typed(this.pick)].filter(Boolean).join("\n");
    if (!typed) return side;
    return side.child(div().text_size(12.5).text_color(t.dim).child("What you had typed:")).child(div().w_full().min_w(0).text_size(13).child(typed))
      .child(h_flex().child(this.button("forget", "Forget it", (cx) => { this.inputs.get(this.pick)?.set_value(""); this.plans.forget(this.pick); this.settle(cx); this.save(); })));
  }

  /** A plan's "Approve all" or "Send this back": at the bottom of its side, and at the end of its card. null: no plan, or its button runs. */
  planBar(c, end) { return c.record && !this.busy.has(this.keyOf(c)) && !this.holds.has(this.keyOf(c)) && !this.sentThere(c) ? this.plans.bar(c, end) : null; }

  /** The card in its place in a list of Projects. `wide`: over the full width, as under All tasks. */
  cardBox(c, wide = false) {
    const t = theme();
    this.inPlace = c;
    this.placed.push(c.title, c.text, c.before?.length, c.said?.length); // what is read later makes it longer
    const box = v_flex().id("card").mx(10).my(3).gap(8).p(10).border(1).border_color(t.accent).rounded(6).bg(t.surface);
    if (!wide) box.max_w(720);
    return this.cardEl = this.fillCard(box, c);
  }

  /** A card's words, line by line (`planRules.cardLines`): **bold** as bold and each address pressable where it stands. `open`: the addresses
   *  that may be pressed; null for the words of somebody else, which stay as typed. */
  words(id, text, open) {
    const box = v_flex().w_full().min_w(0).gap(2), lines = lib.cardLines(text);
    lines.slice(0, lib.LINES).forEach((l, i) => {
      if (l.gap) return box.child(div().h(6));
      const rich = open && /\*\*|`|(https?|file):\/\//.test(l.text);
      let words = id === "w-text" && !rich && open?.message ? messageLine(this, `${id}-${i}`, l.text) : l.text;
      if (rich) {
        const markdown = lib.marked(l.text);
        words = TextView.markdown(`${id}-${i}`, markdown).raw_html(false)
          .on_link_click((url, cx) => { const to = lib.openable(url); if (open.has(to)) this.mail.openUrl(to, cx); })
          .selectable(true); // so an address can be copied
        for (const [from, to] of lib.boldRanges(markdown)) words = words.highlight_range(from, to, theme().border); // Herdr's font shows no bold
      }
      // flex_1 only beside a mark: in a column it would take the line's height away
      box.child(l.mark ? h_flex().w_full().min_w(0).gap(6).items_start().child(div().flex_none().child(l.mark)).child(div().flex_1().min_w(0).child(words)) : div().w_full().min_w(0).child(words));
    });
    const rest = lib.restOf(lines); // Herdr breaks off a draw that takes too long, and the tab would stay empty
    if (rest) box.child(div().w_full().min_w(0).child(rest));
    return box;
  }

  /** What a lookup found (`viewRules.found`): left for the person and the result in the marked block, then copy and the sites. */
  foundBlock(side, c) {
    const t = theme(), read = `${c.pick}\nread`, sites = `${c.pick}\nsites`, f = globalThis.viewRules.found(c.found, this.foundOpen.has(read));
    const flip = (key) => (cx) => { if (!this.foundOpen.delete(key)) this.foundOpen.add(key); cx.notify(); };
    const small = (words) => div().w_full().min_w(0).text_size(this.big(11.5)).child(words);
    const words = (id, text) => TextView.markdown(id, lib.madeWords(text)).raw_html(false).selectable(true)
      .on_link_click((url, cx) => { const to = lib.webOnly(url); if (to) this.mail.openUrl(to, cx); });
    const folding = (id) => h_flex().child(this.button(id, f.fold, (cx) => { lib.madeWords(f.result); flip(read)(cx); })); // its words are made ready at the press: a draw has little time
    if (f.long && this.foundOpen.has(read)) side.child(folding("found-fold-top"));
    const box = v_flex().w_full().min_w(0).gap(4).border_l(3).border_color(ORANGE).pl(8).text_size(this.big(12.5));
    box.child(small(globalThis.viewRules.FOUND_HEAD).text_color(ORANGE));
    if (f.left.length) {
      box.child(small("Left for you").font_semibold().text_color(t.muted));
      f.left.forEach((l, i) => box.child(h_flex().w_full().min_w(0).gap(6).items_start().child(div().flex_none().child("•")).child(div().flex_1().min_w(0).child(words(`${c.pick}-left${i}`, l)))));
    }
    if (f.result) {
      if (f.left.length) box.child(small("Result").font_semibold().text_color(t.muted));
      box.child(div().w_full().min_w(0).child(words(`${c.pick}-result`, f.shown)));
    }
    side.child(box);
    if (f.copy) side.child(h_flex().child(this.button("found-copy", this.copied === `found\n${c.pick}` ? "Copied" : "Copy the result", (cx) => { cx.write_to_clipboard(f.result); this.copied = `found\n${c.pick}`; cx.notify(); })));
    if (f.all && f.sites.length) {
      if (f.sitesHead) side.child(h_flex().child(this.button("found-sites", `${f.sitesHead} ${this.foundOpen.has(sites) ? "▴" : "▾"}`, flip(sites))));
      if (!f.sitesHead || this.foundOpen.has(sites)) side.child(small(f.sitesHead ? f.sites.join(", ") : f.sitesLine).text_color(t.dim));
    }
    if (f.fold) side.child(folding("found-fold"));
  }

  /** The size of what is read: a bit larger in Details. */
  big(px) { return px; }

  /** One card's words and buttons, put into `side`: the column beside a list, or its box in one. A plan's button is not among them.
   *  `foot`: where the buttons go, if not under the words. `page`: it is a page of its own, which opens with the strip. */
  fillCard(side, c, foot = side, page = false) {
    const t = theme();
    const head = h_flex().gap(8).items_center()
      .child(div().w(9).h(9).flex_none().rounded(c.sender.round ? 5 : 2).bg(t.muted))
      .children(c.permission ? [div().flex_none().text_size(this.big(12)).font_semibold().text_color(ORANGE).child("Permission")] : [])
      .child(div().flex_1().min_w(0).text_size(this.big(12)).text_color(t.muted).child([c.sender.name, c.kind, c.project, c.stamp && !c.due ? "" : c.when, c.stamp].filter(Boolean).join(" · ")));
    side.child(head);
    const topic = lib.topicWith(this.topics.data, c.item, { task: c.task, message: c.pick.startsWith("m:s:") && c.pick.slice(4) });
    if (topic && topic.name !== this.topics.open) side.child(h_flex().child(this.button("card-topic", `Topic: ${lib.clip(topic.title, 60)} ›`, (cx) => this.topics.fromCard(topic, c, cx))));
    const theirs = c.item?.ask === "heard"; // the lines under it are the answers of the person outside: nothing in them is pressed
    const open = c.found ? null : new Set(lib.addresses(c.title, c.text, ...lib.ourBullets(c), c.came?.text, c.report)); // a lookup's summary has nothing to press either
    if (open) open.message = c.pick.startsWith("m:"); // its words name topics and plans
    side.child(this.words("w-title", c.title, open).text_size(this.big(15)).font_semibold());
    detailsPage(this, side, { top: page ? lib.cardTop(this.data, c) : null, needs: () => this.cardBody(side, c, foot, open, theirs) });
    return side;
  }

  /** What is on a card under its title: its words, its buttons and what was said. */
  cardBody(side, c, foot, open, theirs) {
    const t = theme();
    if (c.chat) side.child(bubble(this, { ...c.chat, key: `${c.pick}-own` }));
    else if (c.text) side.child(this.words("w-text", c.text, open).text_size(this.big(13)));
    if (c.found) this.foundBlock(side, c);
    if (c.code) { // all of it, as it stands: no mark-up is read in it, and nothing is folded away
      const box = v_flex().w_full().min_w(0).border(1).border_color(ORANGE).rounded(6).px(8).py(6).text_size(this.big(12.5));
      for (const l of c.code.split("\n")) box.child(div().w_full().min_w(0).child(l || " "));
      side.child(box);
    }
    if (c.has) side.child(div().w_full().min_w(0).text_size(this.big(12.5)).text_color(t.muted).child(c.has));
    if (c.left) side.child(div().w_full().min_w(0).text_size(this.big(12.5)).child(`Where you left off: ${c.left}`));
    c.bullets.forEach((b, i) => side.child(this.words(`w-b${i}`, `• ${b}`, theirs ? null : open).text_size(this.big(13))));
    if (c.plan) side.child(div().w_full().min_w(0).text_size(this.big(12)).text_color(t.dim).child(`Plan: ${c.plan}`));
    if (c.record) side.child(this.plans.block(c));
    if (c.came) side.child(bubble(this, { key: `${c.pick}-came`, who: "Reply", when: c.came.when, text: c.came.text }));
    const dates = [c.due && `Due ${c.due}`, c.deadline && `Deadline ${c.deadline}`].filter(Boolean).join(" · ");
    if (dates) side.child(div().text_size(this.big(11.5)).text_color(t.dim).child(dates));
    if (c.board && c.attrs?.length) {
      const under = (name) => c.rows.more.some((s) => s.action === name); // its choices stand under the button of the same name
      const grid = h_flex().flex_wrap().gap(10);
      for (const a of c.attrs) {
        const text = div().text_size(this.big(12)).text_color(t.muted).child(`${lib.attributeLabel(a.name)}: ${a.value}${a.choices ? " ▾" : ""}`);
        grid.child(!a.choices ? text : text.id(`at-${a.name}`).cursor_pointer().hover((s) => s.text_color(t.foreground))
          .on_click((_e, cx) => { this.changing = this.changing === a.name ? null : a.name; if (under(this.changing)) this.moreCard = c.pick; cx.notify(); }));
      }
      side.child(grid);
      if (!under(this.changing)) this.choicesOf(side, c);
    }
    if (c.tick) side.child(div().w_full().min_w(0).text_size(this.big(12.5)).text_color(t.blocked).child(c.tick));
    if (c.report && c.report !== c.text) side.child(this.words("w-report", `Report: ${c.report}`, open).text_size(this.big(12.5)).text_color(t.muted));
    const mix = this.views.worked;
    const start = c.unstarted && lib.startWhere(c, lib.worker(this.status, Date.now(), mix, this.data.queue), mix, !!mix && this.views.table().all.some((r) => r.id === c.pick));
    if (start) {
      side.child(div().w_full().min_w(0).text_size(this.big(12.5)).text_color(t.muted).child(start.words));
      side.child(h_flex().child(this.button("to-start", start.label, (cx) => (start.go === "views" ? this.choose("topics", cx) : this.show(null, cx)), true)));
    }
    if (c.proof) {
      side.child(div().w_full().min_w(0).text_size(this.big(12)).text_color(t.muted).child(`Changes on ${c.proof.branch}: ${c.proof.files.join(", ") || "none"}`));
      if (c.proof.tests) side.child(div().w_full().min_w(0).text_size(this.big(12)).text_color(t.muted).child(`Tests: ${c.proof.tests}`));
    }
    if (this.busy.has(this.keyOf(c))) return foot.child(div().text_size(12).text_color(t.working).child("Working…"));
    if (this.holds.has(this.keyOf(c))) return foot.child(h_flex().child(this.button("undo-answer", "Undo (sending in a moment)", (cx) => this.unhold(this.keyOf(c), cx), true)));
    if (this.sentThere(c)) return foot.child(div().text_size(12).text_color(t.working).child("Being sent…"));
    if (c.permission && !(this.asked?.pick === c.pick && this.asked.is === c.is)) { // not the one the owner opened
      foot.child(div().w_full().min_w(0).text_size(12).text_color(t.muted).child("It asks this now, and you haven’t opened it yet."));
      return foot.child(h_flex().gap(6).child(this.button("show-prompt", "Show the answers", (cx) => { if (Date.now() - this.movedAt >= 500) this.open(c.pick, cx, true); cx.notify(); }))
        .child(this.standardButton(c, c.standard[0])));
    }
    if (c.taskCard) {
      this.taskButtons(foot, c);
      const asks = lib.asksHere(c) && this.inputs.get(lib.askBox(c.pick)), send = asks && [...c.rows.show, ...c.rows.more].find((s) => s.action === "discuss");
      if (asks) foot.child(h_flex().flex_wrap().gap(6).items_center().w_full()
        .child(div().flex_1().min_w(160).border(1).border_color(t.border).rounded(6).px(8).py(2).child(Input.new(asks))).child(this.standardButton(c, send)));
    }
    else this.cardButtons(foot, c);
    if (c.asked) this.topics.thingFoot(foot, c.asked, c.words && this.inputs.get(c.pick));
    if (!c.taskCard && c.pick?.startsWith("c:q:")) this.cardLink(foot, c);
    if (this.told?.pick === c.pick) foot.child(div().w_full().min_w(0).text_size(12).text_color(t.muted).child(this.told.words));
    const actions = h_flex().flex_wrap().gap(6);
    if (c.closeTask) actions.child(this.closer(c, "close", "Close task", "close", "-"));
    if (c.stop) actions.child(this.button("stop-card", "Stop", (cx) => this.busyStop(cx)));
    foot.child(actions);
    return this.cardEnd(side, c);
  }

  cardLink(side, c) {
    if (!this.page) return; // More holds only Copy link
    const open = this.linkOpen === c.pick;
    const row = h_flex().flex_wrap().gap(6).child(this.button("card-link", open ? "Less ▴" : "More ▾", (cx) => { this.linkOpen = open ? null : c.pick; this.topics.more = null; this.copied = null; cx.notify(); }));
    if (open) row.child(this.copyButton("card", c.pick.slice(4)));
    side.child(row);
  }

  /** A card's answers, its box and what else it offers. */
  cardButtons(side, c) {
    const t = theme();
    const answers = c.record ? c.answers.filter((a) => a.action !== "approve") : c.answers; // a plan's Approve is its own button
    if (answers.length) {
      const row = h_flex().flex_wrap().gap(6);
      for (const a of answers) {
        if (c.board && a.action === "done") row.child(this.closer(c, "a-done", "Done", "done", "-"));
        else if (c.tool === "gi" && a.value === "close") row.child(this.closer(c, "a-close", a.label, "answer", "close"));
        else row.child(this.button(`a-${a.id}`, a.label, (cx) => this.press(a.action, cx, a.value), a.strong));
      }
      side.child(row);
      if (c.hint) side.child(div().w_full().min_w(0).text_size(11.5).text_color(t.dim).child(c.hint));
    }
    const input = c.words ? this.inputs.get(c.pick) : null;
    const two = input && c.record && this.planBar(c, "-end"); // a plan's two buttons stand together under its box
    if (input) {
      const row = h_flex().flex_wrap().gap(6).items_center().w_full()
        .child(div().flex_1().min_w(160).border(1).border_color(t.accent).rounded(6).px(8).py(2).child(Input.new(input)));
      if (!two) row.child(this.button(c.words.id, c.words.label, (cx) => this.press(BESIDE[c.words.id], cx), c.words.strong));
      side.child(row);
      if (two) side.child(two);
      else if (c.words.next) side.child(div().w_full().min_w(0).text_size(11.5).text_color(t.dim).child(c.words.next));
    }
    if (c.standard.length) {
      const row = h_flex().flex_wrap().gap(6);
      for (const s of c.standard) row.child(this.standardButton(c, s));
      side.child(row);
      const off = this.snoozing && c.standard.find((s) => s.ask);
      if (off) side.child(this.snoozeRow(off.label, off.ask));
    }
  }

  /** What the picked attribute of a task can be made, and for its date a box. */
  choicesOf(side, c) {
    const t = theme(), a = !this.busy.has(this.keyOf(c)) && c.attrs?.find((x) => x.name === this.changing && x.choices);
    if (!a) return;
    const row = h_flex().flex_wrap().gap(6).items_center().child(div().text_size(this.big(11.5)).text_color(t.dim).child(lib.attributeLabel(a.name)));
    for (const o of a.choices) row.child(this.button(`set-${o.value}`, o.label, (cx) => this.press("set", cx, [a.name, o.value]), a.now.includes(o.value)));
    side.child(row);
    if (a.date && this.dueBox) side.child(h_flex().gap(6).items_center().w_full()
      .child(div().flex_1().min_w(0).border(1).border_color(t.border).rounded(6).px(8).py(2).child(Input.new(this.dueBox))).child(this.button("set-due", "Set", (cx) => this.setDue(cx))));
  }

  standardButton(c, s) {
    return this.button(`s-${s.id}`, s.label, (cx) => this.does(c, s, cx), s.strong);
  }

  /** What a press of one of a card's standard buttons does. `given`: the card, where it isn't the picked one. */
  does(c, s, cx, given) {
      if (lib.ASKS.includes(s.action)) { this.changing = this.changing === s.action ? null : s.action; cx.notify(); return; }
      if (s.action === "snooze") { this.snoozing = !this.snoozing; cx.notify(); return; }
      if (s.action === "show-task") { this.choose("tasks", cx); this.open(`t:${c.task}`, cx); return; }
      if (s.action === "window") return this.goWindow(c.address);
      if (s.action === "store") return void cx.spawn(async () => { await exec("open", [`${TODOIST}${c.task.slice(1)}`]); });
      this.press(s.action, cx, s.action !== "discuss" ? "-" : undefined, given, false); // what is in the box is for Ask only
  }

  /** A card's buttons as they stand now: with its "More" unfolded, those under it too. */
  unfoldedCard(id, buttons) {
    const more = buttons.find((b) => b.id === "more");
    if (!more || !this.rowMore.has(id)) return buttons;
    return [...buttons.filter((b) => b !== more), { ...more, label: "Less" }, ...more.under]; // Less stands where More stood: a second press there runs nothing
  }

  foldCard(id, cx) {
    if (!this.rowMore.delete(id)) this.rowMore.add(id);
    cx.notify();
  }

  /** A press on a button of a card in the list: what the same button of the opened card runs. "Read it", and what asks something
   *  first, open the card there. */
  cardPress(id, b, cx) {
    if (b.id === "more") return this.foldCard(id, cx);
    if (b.id === "read") return this.open(id, cx);
    if (b.ask || b.words) { this.open(id, cx); this.snoozing = !!b.ask; return cx.notify(); }
    const c = lib.card(this.data, id, null), a = c && lib.onOpened(c, b);
    if (!a) return;
    if (a.action === "done" && (c.board || c.taskCard)) return this.finish(c, cx);
    if (c.tool === "gi" && a.value === "close") return this.finish(c, cx, "answer", "close");
    if ([...(c.answers ?? [])].includes(a)) return this.press(a.action, cx, a.value, c, false);
    if (lib.ASKS.includes(a.action) || a.action === "discuss") { // its choices, or its box, are on the opened card
      this.open(id, cx);
      [this.moreCard, this.changing] = [id, lib.ASKS.includes(a.action) ? a.action : null];
      return cx.notify();
    }
    this.does(c, a, cx, c);
  }

  /** A button of a card. One pressed just after the list moved was aimed at what stood there before. */
  cardButton(id, what, label, press, strong) {
    return this.button(`card:${id} ${what}`, label, (cx) => { if (Date.now() - this.shiftedAt >= 500) press(cx); }, strong)
      .min_w(0).max_w_full(); // a long answer wraps inside the card
  }

  /** A thing as a bigger card: the dot, its title and its line, which open it, and under them `buttons`. `whole`: the title is drawn
   *  to its end, as there is an answer on the card. */
  bigCard({ head, dot, title, about, line, side, on, whole, open, buttons }) {
    this.placed.push(title, about, !!line, !!side, buttons.length);
    const t = theme(), name = div().w_full().min_w(0).text_size(13).line_height("18px").font_semibold().text_color(t.foreground).child(title);
    if (!whole) name.max_h(36).overflow_hidden(); // two rows at most
    const words = v_flex().flex_1().min_w(0).child(name);
    if (about) words.child(div().w_full().min_w(0).text_size(12).text_color(t.muted).child(about));
    if (line) words.child(div().w_full().min_w(0).truncate().text_size(12).text_color(t.muted).child(line));
    if (side) words.child(div().w_full().min_w(0).truncate().text_size(12).text_color(t.dim).child(side));
    const card = v_flex().mx(6).my(3).border(1).border_color(on ? t.accent : t.border).rounded(8).bg(on ? t.selected : t.surface)
      .child(h_flex().id(head).w_full().gap(8).items_start().px(8).py(6).cursor_pointer().hover((s) => s.bg(t.raised)).child(dot).child(words)
        .on_click((e, cx) => { if (!(e?.click_count > 1)) open(cx); }));
    if (buttons.length) card.child(h_flex().flex_wrap().gap(6).items_center().pl(24).pr(8).pb(8).children(buttons));
    return card;
  }

  /** A line of a list as a card; null: it stays a line. */
  entryCard(r, on, open = (cx) => this.open(r.id, cx)) {
    if (this.cardsDrawn >= this.cardsMost) return null; // more would be cut off with the page
    const thing = lib.cardThing(this.data, this.topics.data, r.id, lib.CARD_WORDS[this.narrow ? "narrow" : "wide"]);
    if (!thing) return null;
    this.cardsDrawn++;
    this.rows++; // a card is twice a line
    const t = theme(), words = (x) => div().py(3).text_size(12).text_color(t.working).child(x);
    const closing = thing.closes && this.closing.has(thing.closes);
    const buttons = this.busy.has(thing.key) ? [words("Working…")]
      : this.holds.has(thing.key) ? [this.cardButton(r.id, "undo", "Undo (sending in a moment)", (cx) => this.unhold(thing.key, cx), true)]
      : closing ? [this.cardButton(r.id, "undo", "Undo (closing in a moment)", (cx) => this.undoDone(thing, cx), true)]
      : this.unfoldedCard(r.id, thing.buttons).map((b) => this.cardButton(r.id, b.id === "answer" ? `answer:${b.value}` : b.id, b.label, (cx) => this.cardPress(r.id, b, cx), b.main));
    return this.bigCard({ head: `row-${r.id}`, dot: this.dot(r.dot), title: thing.title ?? r.title, about: thing.title && thing.about, line: r.sub, side: r.note ?? r.right, on,
      whole: !!thing.title, open, buttons });
  }

  snoozeRow(words, times) {
    const t = theme();
    const hide = h_flex().flex_wrap().gap(6).items_center().child(div().text_size(11.5).text_color(t.dim).child(words));
    for (const [label, when] of times) hide.child(this.button(`z-${when}`, label, (cx) => this.press("snooze", cx, when)));
    return hide;
  }

  /** A task's card: its buttons, the rest of them behind "More", and under those what one of them asks. */
  taskButtons(side, c) {
    const t = theme();
    const { show } = c.rows, more = c.rows.more.filter((s) => s.action !== "discuss" || !this.inputs.has(lib.askBox(c.pick))), has = (id) => more.some((s) => s.id === id);
    const typed = has("wait") && !!this.waitBox?.value(), waits = typed || has("wait") && this.changing === "wait"; // what was typed stays in sight
    const open = more.length > 0 && (this.moreCard === c.pick || typed);
    const row = h_flex().flex_wrap().gap(6), one = (s) => (s.action === "done" ? this.closer(c, "a-done", s.label, "done", "-", s.strong) : this.standardButton(c, s));
    for (const s of show) row.child(one(s));
    if (more.length) row.child(this.button("card-more", open ? "Less ▴" : "More ▾", (cx) => { this.moreCard = open ? null : c.pick; cx.notify(); }));
    side.child(row);
    const off = this.snoozing && show.find((s) => s.ask);
    if (off) side.child(this.snoozeRow(off.label, off.ask));
    if (!open) return;
    const under = v_flex().gap(6).p(8).border(1).border_color(t.border).rounded(6);
    const others = h_flex().flex_wrap().gap(6);
    for (const s of more) others.child(one(s));
    under.child(others);
    const field = (input) => div().flex_1().min_w(160).border(1).border_color(t.border).rounded(6).px(8).py(2).child(Input.new(input));
    if (lib.ASKS.includes(this.changing) && has(this.changing)) this.choicesOf(under, c);
    if (waits && this.waitBox) under.child(h_flex().flex_wrap().gap(6).items_center().w_full().child(field(this.waitBox)).child(this.button("wait", "Wait", (cx) => this.press("wait", cx))));
    if (c.about) under.child(div().w_full().min_w(0).text_size(12).text_color(t.muted).child(c.about));
    if (c.where) under.child(div().w_full().min_w(0).text_size(12).text_color(t.dim).child(c.where));
    side.child(under);
  }

  /** Under a card: what the user said last and the reply stand open, what was said before is folded. */
  cardEnd(side, c) {
    const t = theme();
    const talk = lib.cardTalk(c), open = talk && (this.talkOpen?.pick === c.pick ? this.talkOpen.open : talk.fresh); // a reply stands open till the user says more
    if (talk) side.child(this.topics.talkLine(h_flex().id("card-talk"), open ? { ...talk, newest: "" } : talk, (cx) => { this.talkOpen = { pick: c.pick, open: !open }; cx.notify(); }));
    if (open) for (const m of c.said) side.child(bubble(this, { key: m.id, mine: m.who === "You", who: m.who, when: m.when, text: m.text ?? "" }));
    if (c.waits) side.child(div().w_full().min_w(0).text_size(this.big(12)).text_color(t.muted).child(c.waits));
    const by = c.again && !this.sends(c) && [c.words, ...c.standard].map((b) => b && (BESIDE[b.id] ?? b.action)).find((a) => a === "discuss" || a === "not-right");
    if (by) side.child(h_flex().child(this.button("say-again", "Send again", (cx) => this.press(by, cx, c.again))));
    if (c.before.length && (!talk || open)) {
      fold(this, side, `${c.pick}/before`, "before", (shut) => `${shut ? "Hide what" : "What"} came before (${c.before.length})`, () => {
        const shown = c.before.slice(-lib.SAID_SHOWN);
        if (shown.length < c.before.length) side.child(div().text_size(11.5).text_color(t.dim).child(`The last ${shown.length} of them:`));
        for (const m of shown) {
          const mine = m.who === "you" || m.who === "You";
          side.child(bubble(this, { key: m.id, mine, who: [mine ? "You" : m.who, m.kind].filter(Boolean).join(" · "), when: m.when, text: m.text ?? "" }));
        }
      });
    }
    if (c.looked) side.child(div().w_full().min_w(0).text_size(this.big(13)).text_color(t.foreground).child(c.looked));
    return side;
  }

  render(cx) {
    if (this.handed) return div();
    if (this.menu) return this.drawMenu();
    if (cx && !checking()) this.follows(cx);
    if (this.cut > 1 && this.unfolded.size) { this.unfolded.clear(); if (cx) this.step(cx, () => this.save()); } // Herdr broke off the last two draws: what is unfolded is kept, so it would again
    if (this.cut > 1) this.choosingPick = false; // so does the open list of projects
    // a long page is near the limit as lines; one that was broken off is drawn again at once, as lines
    this.cardsMost = this.cut || this.linesDrawn > lib.ROWS_MOST ? 0 : lib.CARDS_MOST;
    if (cx && this.asCards && !this.cut && !checking()) cx.timer.after(1, (cx) => { if (this.cut === 1) cx.notify(); });
    this.cut = (this.cut ?? 0) + 1;
    this.rows = 0;
    this.cardsDrawn = 0;
    this.placed = [this.pick, !!this.notice];
    this.openHere = new Set();
    const drawn = lib.oneDraw(() => this.mail.drawing(() => (this.railed ? rail.draw(this, this.screen()) : this.screen())));
    this.cut = 0; // not reached by a draw that is broken off
    this.linesDrawn = this.rows - this.cardsDrawn;
    const placed = this.placed.join("\n");
    if (this.wasPlaced !== undefined && placed !== this.wasPlaced) this.shiftedAt = Date.now();
    this.wasPlaced = placed;
    if (cx && !checking()) this.topics.bring(cx);
    return drawn;
  }

  /** What was changed outside this copy, taken in one step after a draw notices it: the setting, a clicked link, words typed in the other copy. */
  follows(cx) {
    const main = this.hands && lib.inMain(layoutOptions()), typed = shared(lib.TYPED);
    if (main !== this.main) { this.main = main; this.step(cx, (cx) => this.turned(cx)); }
    this.there = main && panes().some((p) => p.mod === lib.DETAILS) ? shared(lib.THERE) ?? null : null;
    if (typed && typed.n !== this.typedN) this.step(cx, () => this.takeTyped());
    this.takeLink(cx);
  }

  step(cx, act) {
    cx.spawn(async (cx) => {
      await new Promise((go) => cx.timer.after(1, go));
      act(cx);
      cx.notify();
    });
  }

  screen() {
    const t = theme();
    this.inPlace = null;
    const root = v_flex().id("overview").size_full().bg(t.background).text_color(t.foreground).text_size(13).child(this.top())
      .on_size_change((size, cx) => this.sized(size.width, cx));
    if (this.linked) root.child(this.linkedBar());
    if (settingsPage.open(this) && !this.sought) return settingsPage.draw(this, root);
    if (walk.open(this) && !this.sought) return walk.draw(this, root);
    if (this.sought && this.data) {
      for (const trouble of [lib.failedWords(this.data), lib.saidFailed(this.data)]) if (trouble) root.child(div().px(10).py(4).text_size(12).text_color(t.blocked).child(trouble));
      if (this.notice) root.child(div().px(10).py(4).text_size(12).text_color(t.blocked).child(this.notice));
      if (this.narrow) return this.cardOpen() ? this.cardPage(root) : root.child(h_flex().flex_1().min_h(0).child(this.results()));
      return root.child(h_flex().flex_1().min_h(0).child(this.results()).child(this.drawCard()));
    }
    if (this.word === "mail") { // before the queue's own trouble: mail doesn't need `gi`
      if (this.notice) root.child(div().px(10).py(4).text_size(12).text_color(t.blocked).child(this.notice));
      return this.mail.draw(root);
    }
    if (!this.data) {
      return root.child(div().p(14).text_color(this.error ? t.blocked : t.dim).child(this.error ? `Can't read the queue: ${lib.plain(this.error, false)}` : "Loading…"));
    }
    const projects = this.word === "topics";
    if (this.word === "jobs" && !this.sought) {
      if (this.notice) root.child(div().px(10).py(4).text_size(12).text_color(t.blocked).child(this.notice));
      return this.jobs.draw(root);
    }
    if (this.word === "sessions" && !this.sought) {
      for (const [list, why] of [["the projects", this.topics.error], ["the lists", this.error]]) if (why) root.child(div().px(10).py(4).text_size(12).text_color(t.blocked).child(`Can't refresh ${list}: ${lib.plain(why, false)}`));
      this.placed.push(!!this.topics.error, !!this.error); // those lines move the list
      if (this.notice) root.child(div().px(10).py(4).text_size(12).text_color(t.blocked).child(this.notice));
      return this.topics.drawSessions(root);
    }
    if (this.picking && this.word === "messages") root.child(this.whoseRow());
    const lost = this.word === "messages" ? lib.saidFailed(this.data) : lib.failedWords(this.data);
    if (lost) root.child(div().px(10).py(4).text_size(12).text_color(t.blocked).child(lost));
    if (this.error) root.child(div().px(10).py(4).text_size(12).text_color(t.blocked).child(`Can't refresh: ${lib.plain(this.error, false)}`));
    if (this.notice) root.child(div().px(10).py(4).text_size(12).text_color(t.blocked).child(this.notice));
    const row = this.cardRow.draw(root);
    if (projects) {
      if (this.topics.error && this.topics.data) root.child(div().px(10).py(4).text_size(12).text_color(t.blocked).child(`Can't refresh the projects: ${lib.plain(this.topics.error, false)}`));
      const old = lib.todoistAge(this.topics.data);
      if (old) root.child(div().px(10).py(4).text_size(12).text_color(t.blocked).child(old));
      const mute = this.topics.data?.trouble; // why some sessions show without their words
      if (mute) root.child(div().px(10).py(4).text_size(12).text_color(t.blocked).child(mute));
      if (this.narrow && row) return row.cur === "end" ? root : root.child(h_flex().flex_1().min_h(0).child(this.drawCard()));
      if (this.narrow && this.cardOpen()) return this.cardPage(root);
      return this.topics.draw(root);
    }
    if (this.narrow) return this.cardOpen() ? this.cardPage(root) : root.child(h_flex().flex_1().min_h(0).child(this.table()));
    return root.child(h_flex().flex_1().min_h(0).child(this.table()).child(this.drawCard()));
  }

  /** Narrow: the picked card takes the whole width, and "‹ Back" gives the list again, where it was left. */
  cardPage(root) {
    const from = this.lead?.id === this.pick && this.word === "topics" && this.topics.trail.at(-1); // a link opened it: back to where that was pressed
    return root.child(from ? this.backBar(`‹ ${this.topics.placeName(from)}`, (cx) => this.topics.stepBack(cx)) : this.backBar("‹ Back", (cx) => this.show(null, cx)))
      .child(h_flex().flex_1().min_h(0).child(this.drawCard()));
  }

  backBar(words, press) {
    return h_flex().px(10).py(4).border_b(1).border_color(theme().border).child(this.button("back", words, press));
  }
}
