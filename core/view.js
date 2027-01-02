// A view: what is in it, by which fields, in which order, and its words. One file of rules for every screen, as plan.js is for
// plans: the Mac's panels have it as lib-view.js (a link, a real file once installed), a page loads it as a plain script. What may be saved is
// core/views.py, which has the same words (tests/test_views.mjs).
// So it imports and exports nothing, and leaves what it offers in `viewRules`.
// Each screen turns what it has into things: {id, what, title, project, projectName, active, area, status, step, due, deadline, asleep, place,
// minutes, at, last}, and a topic that is done what `doneOf` adds. `project` is a label ("" for none), `active` whether that project's note is active, `at` a time, `due` a date.
(() => {
  "use strict";
  const ACTIVE = "*active"; // a view's `project`: any whose note is active; a label never has a `*`
  const PLAIN = { what: "", project: "", area: "", status: "", step: "", due: "", place: "", minutes: 0, show: "", group: "project", order: "" };
  const ASKS = ["plan", "question", "try"];
  const KINDS = { "": [...ASKS, "task"], asks: ASKS, work: ["topic", "session"] }; // topics, projects, messages and results are picked by name, so nothing stands twice in a view
  const kinds = (what) => KINDS[what] ?? [what];

  const WHATS = [["", "everything to do"], ["project", "projects"], ["topic", "topics"], ["asks", "questions, plans, to try"], ["plan", "plans"], ["question", "questions"],
    ["try", "things to try"], ["task", "tasks"], ["message", "messages"], ["result", "results"], ["work", "topics and sessions"]];
  // the groups of "work", in order: [name, the states in it, folded]. What is on no topic and doesn't wait is a group of its own
  // a topic's `status` is its `list` from core/topics.py: "stopped" is what is with the desk
  const LOOSE = 3, WORK = [["Needs you", ["needs"]], ["With the desk", ["stopped"]], ["Working now", ["works"]], ["Sessions on no topic", []], ["Planned", ["planned", "idea"], true], ["Waiting", ["blocked"], true]];
  const workGroup = (t) => { if (t.what === "session") return t.status === "needs" ? 0 : LOOSE; const n = WORK.findIndex(([, has]) => has.includes(t.status)); return n < 0 ? 1 : n; };
  // in the order the left side of Projects has them (`core/one_view.py`)
  const STATUS = { needs: "Needs me", stopped: "With the desk", works: "In progress", planned: "Planned", blocked: "Waiting", idea: "No plan yet", tasks: "Only tasks", nothing: "Nothing open", done: "Done", signed: "Signed off" };
  // whose turn a thing is (`turn` in core/topics.py), in the words of every page and list, and in the lists' order
  const TURNS = { you: "Needs you", desk: "With the desk", runs: "Working now", planned: "Planned", waits: "Waiting", done: "Done" };
  const LISTED = { needs: TURNS.you, stopped: TURNS.desk, works: TURNS.runs, planned: TURNS.planned, blocked: TURNS.waits, done: TURNS.done };
  /** Where a thing stands, in its kind's words: a topic and a project say whose turn it is. */
  const statusWord = (what, status) => ((what === "topic" || what === "project") && LISTED[status]) || STATUS[status] || "";
  const listed = (t) => t.list ?? t.state; // from an older Mac a topic has no `list`
  /** All projects has the cards. A topic that is the user's or the desk's and that no card and no line there says stands in it by itself. */
  const noCard = (t) => !t.taking && !t.wait && ["needs", "stopped"].includes(listed(t)) && (t.state !== "needs" || t.cards.every((c) => c.waits_for_reply));
  const PAGE_ORDER = ["strip", "needs", "next", "done", "folded"]; // every page in Details
  const DONE_SHOWN = 3; // of what is done, the newest; the rest is folded
  /** The strip on top of a page, from what `stands` said of the thing ({turn, act, line, since}); null where that wasn't said. Nothing is worked out
   *  here: {turn, head, sub}. `since`: how long, in words. */
  function strip({ turn, list, act, line, out, begins }, since = "") {
    if (begins) return { turn: "planned", head: `${BEGINS}: ${line}`, sub: since && since !== "now" ? `since ${since}` : "" };
    if (list === "planned") turn = list; // it waits for nothing but its turn to be built: the lists' word
    if (!TURNS[turn]) return null;
    if (turn === "waits") line = line?.replace(/^waits for /i, "for "); // the strip's own word says "Waiting"
    const words = turn === "done" ? out || line : ["runs", "waits", "planned"].includes(turn) ? line || act : act || line;
    const also = turn === "you" || turn === "desk" ? (line && line !== words ? line : "") : turn === "waits" && act && act !== words ? `for ${act}` : "";
    const sub = [turn === "desk" && "You: nothing.", also, since && since !== "now" && (turn === "runs" ? `for ${since}` : `since ${since}`)].filter(Boolean).join(" · ");
    return { turn, head: words ? `${TURNS[turn]}: ${words}` : TURNS[turn], sub };
  }
  const HAS = { plan: ["needs"], question: ["needs"], try: ["needs"], task: ["needs", "works", "blocked", "planned", "idea", "done"],
    topic: ["needs", "stopped", "works", "blocked", "planned", "idea", "done", "signed"], project: Object.keys(STATUS).filter((s) => s !== "signed") };
  const STEPS = { plan: "Plan", build: "Build", review: "Review", release: "Release", check: "Check" };
  const PLACES = { home: "at home", errands: "on errands", phone: "by phone", computer: "at the computer", driving: "in the car", online: "online" };
  const AREAS = ["work", "home", "personal", "family", "financial"];
  const DUE = { today: "today or late", week: "this week or late" };
  const MINUTES = [0, 2, 5, 10, 15, 30, 60];
  const NOT_DUE = ["done", "blocked", "idea"]; // a task that is done, waits or is in the backlog
  const GROUPS = { project: "by project", status: "by state", queue: "as a queue", date: "by due date", none: "no groups" };
  // the groups of a queue, in their order: the name, the states in it, and whether it is folded or numbered
  const BEGINS = "Begins by itself"; // Start was pressed on a Mac without a server, and it waits for its turn (core/starts.py)
  const inQueue = (t) => (t.begins ? "begins" : t.status);
  const QUEUE = [["Needs you", ["needs"], "folded"], ["Working now", ["works"]], [BEGINS, ["begins"]], ["With the desk", ["stopped"]], ["Planned, in this order", ["planned", "idea"], "numbered"], ["Waiting", ["blocked"], "folded"], ["Done", ["done", "signed"], "folded"]];
  const DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
  const ORDERS = { "": "the usual", new: "newest first", old: "oldest first", due: "by due date" };
  const DATES = ["Late", "Today", "Next 7 days", "Later", "No date"];
  const cap = (s) => s && s[0].toUpperCase() + s.slice(1);

  const statuses = (what) => { if (what === "work") return []; const has = kinds(what).flatMap((k) => HAS[k] ?? []); return Object.keys(STATUS).filter((s) => has.includes(s)); };

  /** The step a topic is at: its first open one, any chunk being "build". A topic that is done or has no steps is at none. */
  function stepOf({ steps, state }) {
    const next = steps.find((s) => !s.done);
    return !next || state === "done" || state === "signed" ? "" : Object.keys(STEPS).find((k) => k !== "build" && STEPS[k] === next.name) ?? "build";
  }

  /** A typed name as `gi` keeps it (`clean` in core/record.py), so that it is found again by it. */
  const nameOf = (typed) => [...typed.replace(/[\p{Cf}\p{Cs}\x00-\x1f\x7f-\x9f]/gu, "").trim()].slice(0, 120).join("").trim();

  function another(name, names) {
    const there = new Set(names.map((n) => n.toLowerCase()));
    let out = name;
    for (let n = 2; there.has(out.toLowerCase()); n++) out = `${name} ${n}`;
    return out;
  }

  /** What each field may be in a view of this kind; a field with one value has nothing to pick. Any project and area may be named. A task has no
   *  step, one that is done no date, and one that waits or has no plan yet isn't due: with those picked, the view would be empty for ever. */
  function allowed(what, { status = "", step = "", minutes = 0 } = {}) {
    // topics and sessions together: picked by project and area only, grouped one way
    if (what === "work") return { what: WHATS.map(([k]) => k), status: [""], step: [""], due: [""], place: [""], minutes: [0], show: [""], group: ["work"], order: [""] };
    const has = (...k) => kinds(what).some((x) => k.includes(x)), some = (yes, values, none) => (yes ? values : [none]);
    const tasks = has("task") && !step, dated = tasks && status !== "done";
    return {
      what: WHATS.map(([k]) => k),
      status: ["", ...statuses(what)],
      step: some(has("topic", "plan"), ["", ...Object.keys(STEPS)], ""),
      due: some(dated && !NOT_DUE.includes(status), ["", ...Object.keys(DUE)], ""),
      place: some(tasks, ["", ...Object.keys(PLACES)], ""),
      minutes: some(has("task", ...ASKS), MINUTES.includes(minutes) || !(Number.isInteger(minutes) && minutes > 0) ? MINUTES : [...MINUTES, minutes].sort((a, b) => a - b), 0),
      show: some(has("topic", "project") || has(...ASKS) && !has("task"), ["", "last"], ""),
      group: what === "project" ? ["status", "none"] : ["project", ...(statuses(what).length > 1 ? ["status"] : []), ...(what === "topic" ? ["queue"] : []), ...(dated ? ["date"] : []), "none"],
      order: ["", ...(what === "task" ? [] : ["new", "old"]), ...(dated ? ["due"] : [])],
    };
  }

  /** A view in full. A pick that means nothing for its kind is dropped, so nothing out of sight narrows a list. */
  function tidy(view) {
    const v = { ...PLAIN, ...view }, what = WHATS.some(([k]) => k === v.what) ? v.what : "", all = allowed(what);
    const may = allowed(what, { status: all.status.includes(v.status) ? v.status : "", step: all.step.includes(v.step) ? v.step : "", minutes: v.minutes });
    const text = (x) => (typeof x === "string" ? x : "");
    return Object.fromEntries(Object.keys(PLAIN).map((k) => [k, k === "what" ? what : k in may ? (may[k].includes(v[k]) ? v[k] : may[k][0]) : text(v[k])]));
  }

  const dayOn = (today, n) => new Date(Date.parse(`${today}T00:00:00Z`) + n * 86400000).toISOString().slice(0, 10);
  /** The rule is `due` in core/one_view.py: due by today, or a deadline by tomorrow, of what is to do or in progress. A week: today and the six days after. */
  function isDue(t, today, span = "today") {
    if (t.asleep || NOT_DUE.includes(t.status)) return false;
    const [due, deadline] = span === "week" ? [dayOn(today, 6), dayOn(today, 6)] : [today, dayOn(today, 1)];
    return !!t.due && t.due <= due || !!t.deadline && t.deadline <= deadline;
  }

  /** Is this thing in the view? `today`: "YYYY-MM-DD". A task that is done is only in a view that asks for what is done. */
  function fits(view, t, today) {
    return kinds(view.what).includes(t.what)
      && (view.status ? t.status === view.status : !(t.what === "task" && t.status === "done"))
      && !(view.what === "work" && OVER.includes(t.status))
      && (!view.step || t.step === view.step)
      && (!view.project || (view.project === ACTIVE ? !!t.active : t.project === view.project))
      && (!view.area || t.area === view.area)
      && (!view.due || isDue(t, today, view.due))
      && (!view.place || t.place === view.place)
      && (!view.minutes || t.minutes > 0 && t.minutes <= view.minutes);
  }

  const firstDate = (t) => [t.due, t.deadline].filter(Boolean).sort()[0] ?? "";
  function dateGroup(t, today) {
    const d = firstDate(t);
    return !d ? "No date" : d < today ? "Late" : d === today ? "Today" : d <= dayOn(today, 6) ? "Next 7 days" : "Later";
  }

  /** The things of a view in groups, [{name, things}]; with no groups one, without a name. The usual order: plans, questions, to try, what is due,
   *  the other tasks as they were handed in, the backlog; topics and projects by where they stand, those that are done the newest first; messages and results newest first. What has no time or date comes last. */
  /** A view as a project's own page shows it, `here` {project, area, active}: that project's things only. null: it is of another project, another area or
   *  of projects, so that page doesn't offer it. */
  function inProject(view, here) {
    const v = tidy(view);
    if (v.what === "project" || v.project && v.project !== (v.project === ACTIVE && here.active ? ACTIVE : here.project) || v.area && v.area !== here.area) return null;
    return { ...v, project: here.project, area: "", group: v.group === "project" ? "none" : v.group };
  }

  function arrange(view, things, today) {
    const states = Object.keys(STATUS), key = new Map();
    const time = (t) => Date.parse(t.at) || 0;
    for (const t of things) {
      const usual = t.what === "topic" || t.what === "project" ? states.indexOf(t.status) : t.what === "message" || t.what === "result" ? -time(t)
        : t.what === "task" ? (isDue(t, today) ? 3 : t.status === "idea" ? 5 : 4) : ASKS.indexOf(t.what);
      const by = view.order === "new" ? -time(t) : view.order === "old" ? time(t) || Infinity : view.order === "due" ? firstDate(t) || "9999" : 0;
      const step = view.group === "queue" ? QUEUE.findIndex(([, has]) => has.includes(inQueue(t))) + (t.status === "idea" ? 0.5 : 0) : -1; // no plan yet: after the planned, whose numbers are Move's
      const part = view.group === "work" ? workGroup(t) : -1;
      key.set(t, part >= 0 ? [part, t.what === "session" ? states.length : usual, t.rank ?? 0] : step < 0 ? [by, usual, OVER.includes(t.status) ? -time(t) : 0] : [step, by, OVER.includes(t.status) ? -time(t) : queueRank(t)]);
    }
    const cmp = (a, b) => (a < b ? -1 : a > b ? 1 : 0); // dates and numbers alike: localeCompare is slow in Herdr
    const sorted = [...things].sort((a, b) => { const x = key.get(a), y = key.get(b); return cmp(x[0], y[0]) || cmp(x[1], y[1]) || cmp(x[2], y[2]); });
    const name = { project: (t) => t.projectName || t.project || cap(t.area) || "No project", status: (t) => statusWord(t.what, t.status), date: (t) => dateGroup(t, today), queue: (t) => QUEUE.find(([, has]) => has.includes(inQueue(t)))?.[0] ?? "", work: (t) => WORK[workGroup(t)][0], none: () => "" }[view.group];
    const groups = new Map();
    for (const t of sorted) { const n = name(t); if (!groups.has(n)) groups.set(n, []); groups.get(n).push(t); }
    const out = [...groups].map(([n, list]) => {
      const how = view.group === "queue" ? QUEUE.find(([name]) => name === n)?.[2] : view.group === "work" && WORK.find(([name]) => name === n)?.[2] && "folded";
      return { name: n, things: list, ...(how && { [how]: true }) };
    });
    const fixed = { status: Object.keys(STATUS).map((s) => statusWord(view.what, s)), date: DATES }[view.group];
    return fixed ? out.sort((a, b) => fixed.indexOf(a.name) - fixed.indexOf(b.name)) : out;
  }

  /** The day of a guess, never a date or an hour. `at` in seconds. */
  function dayOfGuess(at, now) {
    const from = new Date(now), to = new Date(at * 1000), day = (d) => Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()), n = Math.round((day(to) - day(from)) / 86400000);
    return n <= 0 ? "today" : n === 1 ? "tomorrow" : n < 7 ? DAYS[to.getDay()] : n < 9 ? "in a week" : n < 13 ? "in 1½ weeks" : n < 17 ? "in 2 weeks" : `in ${Math.round(n / 7)} weeks`;
  }

  /** What a topic's line says of its time, on both screens: {sub, side, long}. `time`: as `times` in core/pace.py gives it; "" where the line
   *  keeps its own words. `long`: the step in work has taken longer than three of four did. */
  function timeWords(time, state, now) {
    const { left = "", side = "", at, now: live } = time ?? {};
    const min = live ? Math.max(0, Math.round((now / 1000 - live.since) / 60)) : 0, long = !!live?.long && min > live.long;
    const doing = live && `${live.role}, ${min} min so far${long ? ", longer than usual" : live.usual ? `, usually ${live.usual}` : ""}`;
    return { sub: state === "needs" ? "" : [doing, left].filter(Boolean).join(" · "), side: side || (at ? dayOfGuess(at, now) : ""), long };
  }

  /** "last news", the day and the time for a topic's line in a project, on both screens: the newest of what came, read or not, and since when it stands as it does.
   *  "" of a private topic, without a moment, and where the line is about the queue's times. */
  function lastNews(t) {
    const came = (t.page?.came ?? []).filter((x) => x.kind !== "you").map((x) => x.at); // `new_at` alone goes once it was read, and the line would jump back
    const at = Math.max(0, (t.since ?? 0) * 1000, ...[t.page?.new_at, ...came].filter(Boolean).map((x) => Date.parse(x)));
    if (t.private || !at || (t.state === "works" || t.state === "planned") && (t.time?.now || t.time?.at)) return "";
    const d = new Date(at);
    return `last news ${MONTH[d.getMonth()]} ${d.getDate()}, ${clock(d)}`;
  }

  /** What a session's line says of time, on both screens: {long, cache}; "" where there is nothing to say. `since`: when it began to work, or when an
   *  idle one last spoke; `cache`: when its cache ends. Both in seconds. */
  function sessionTimes({ state, since, cache }, now) {
    const min = since && (state === "works" || state === "idle") ? Math.floor((now / 1000 - since) / 60) : 0;
    const long = min < 1 ? "" : min < 60 ? `${min} min` : min < 120 ? "1 hour" : min < 2880 ? `${Math.floor(min / 60)} hours` : `${Math.floor(min / 1440)} days`;
    const left = cache && state !== "works" ? cache - now / 1000 : null;
    return { long, cache: left === null ? "" : left <= 0 ? "cache cold" : left < 60 ? "cache: under 1 min left" : `cache: ${Math.floor(left / 60)} min left` };
  }

  // --- the desk's line-up, in the queue: what runs now, how long, and what the desk does next ---

  /** `duration` in core/pace.py; a test holds the two together. */
  function duration(minutes) {
    if (minutes < 50) return `about ${Math.max(5, Math.floor(minutes / 5 + 0.5) * 5)} min`;
    if (minutes >= 570) return `about ${Math.floor(minutes / 60 + 0.5)} hours`;
    const halves = Math.floor(minutes / 30 + 0.5), whole = Math.floor(halves / 2);
    return `about ${halves % 2 ? (halves === 1 ? "½" : `${whole}½`) : whole} hour${minutes < 75 ? "" : "s"}`;
  }

  /** Minutes till one that is in work is ready: what is left of its step, and the work behind it. */
  const tillReady = ({ due, after = 0 }, now) => Math.max(0, (due - now / 1000) / 60) + after;

  /** `timeWords` for a line of the queue: one in work says how long till it is ready, one with the desk how much work it is. `x`: {status, time, after}. */
  function queueWords({ status, time, after }, now) {
    const out = time ? timeWords(time, status, now) : { sub: "", side: "", long: false };
    if (status === "works" && time?.due) out.side = out.long ? "longer than usual" : duration(tillReady(time, now));
    else if (status === "stopped" && time?.mins) out.side = duration(time.mins);
    if (after) out.sub = [`after ${after}`, out.sub].filter(Boolean).join(" · ");
    return out;
  }

  /** A topic's steps, each with its mark and its time; `now`: in the line-up, where the step in work says how long it still takes. */
  function stepRows(t, now) {
    const next = t.steps.find((s) => !s.done), on = new Set(t.sessions.filter((e) => e.state === "works" || e.state === "waits").map((e) => e.step)), { due } = t.time ?? {};
    const left = now && due ? (queueWords({ status: "works", time: t.time }, now).long ? "longer than usual" : `${duration((due - now / 1000) / 60)} left`) : "";
    return t.steps.map((s) => {
      const here = !s.done && (on.has(s.n) || ((t.state === "stopped" || t.state === "works" && !on.size) && s === next));
      return { name: s.name, mark: s.done ? "✓" : here ? "●" : "○", side: here ? (s === next && left) || (listed(t) === "works" ? "now" : "here") : s.done ? "" : s.work ?? "" };
    });
  }

  /** A view of the queue that narrows nothing: only that one has the line-up's top, test runs and small wishes. */
  const wholeQueue = (v) => v.group === "queue" && v.what === "topic" && !v.project && !v.area && !v.status && !v.step;

  const named = (names) => (names.length ? `for ${names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names.at(-1)}` : names[0]}` : "");

  /** Test runs and going live as things of the queue; `runs` as the glance gives them. Nothing opens on a press: they have no page. */
  function runThings(runs, now) {
    return (runs ?? []).map(({ kind, for: names = [], since, usual }, i) => {
      const min = since ? Math.max(0, Math.round(now / 1000 / 60 - since / 60)) : 0, long = !!since && !!usual && min > usual;
      const title = { tests: "Tests of everything", live: "Going live", queued: "Tests of everything", waits: "Waits to go live" }[kind];
      const sub = [named(names), kind === "queued" && "waits for its turn", since && `${min} min so far${long ? ", longer than usual" : usual ? `, usually ${usual}` : ""}`].filter(Boolean).join(" · ");
      const side = long ? "longer than usual" : since && usual ? duration(usual - min) : kind === "queued" && usual ? duration(usual) : "";
      return { id: `run:${i}`, what: "topic", title, status: kind === "waits" || kind === "queued" ? "stopped" : "works", step: "", due: null, deadline: null, at: null, minutes: 0, project: "", area: "", projectName: "",
        run: { sub, side, long }, time: since && usual ? { due: since + usual * 60, after: 0 } : undefined };
    });
  }

  /** The two lines on top of the queue. `things`: those of the view, runs and all. `clocked`: the next job by the clock, in words. */
  function queueHead(things, now, clocked = "") {
    const running = things.filter((t) => t.status === "works" && !t.over), desk = things.filter((t) => t.status === "stopped" && !t.run);
    const isLong = (t) => (t.run ?? queueWords(t, now)).long, long = running.filter(isLong).length, ready = running.filter((t) => t.time?.due && !t.job && !isLong(t)).map((t) => tillReady(t.time, now));
    const timed = desk.filter((t) => t.time?.mins), of = timed.length ? `, ${duration(timed.reduce((sum, t) => sum + t.time.mins, 0))} of work${timed.length < desk.length ? ` for ${timed.length} of them` : ""}` : "";
    const begin = things.filter((t) => t.begins).length;
    const first = running.length || desk.length || begin ? null : things.filter((t) => t.status === "planned" && t.time?.mins).sort((a, b) => a.rank - b.rank)[0];
    const one = running.length === 1;
    return [running.length ? `${running.length} ${one ? "thing runs" : "things run"} now${long ? `, ${long === 1 ? "one takes" : `${long} take`} longer than usual` : ""}` : "Nothing runs now",
      [begin && `${begin}${running.length ? " more" : ""} ${begin === 1 ? "begins by itself" : "begin by themselves"}, while Overview is open.`, ready.length && `The first is likely ready in ${duration(Math.min(...ready))}.`, desk.length && `${running.length ? "Then " : ""}${desk.length}${running.length ? " more" : ""} for the desk${of}.`,
        first && `First is ${first.title}, ${duration(first.time.mins)} of work.`, clocked && !running.length && `By the clock: ${clocked}.`].filter(Boolean).join(" ")];
  }

  /** In the queue: a working one by when it is ready, and with the desk what can go now, oldest first, then what comes after something else. */
  function queueRank(t) {
    if (t.status === "works") return t.time?.due ? t.time.due + (t.time.after ?? 0) * 60 : 1e18;
    if (t.begins) return t.begins;
    if (t.status !== "stopped") return t.rank ?? 0;
    const since = typeof t.since === "number" ? t.since : Date.parse(t.since) / 1000;
    return (t.after ? 1e12 : 0) + (since || 1e11);
  }

  /** The walk of `run` in core/pace.py, for an order that isn't saved yet: {id: the moment it is likely done}. */
  function walkOf({ pace, side }, rows, now) {
    const queue = rows.filter((r) => !r[1]), active = rows.filter((r) => r[1]).map(([id, due, left]) => [id, left, due < 0 ? now - due : Math.max(now + 1200, due)]), out = {}; // 1200: LEAST there
    let t = now;
    while (active.length || queue.length) {
      while (queue.length && active.length < side) { const [id, , left] = queue.shift(); active.push([id, left, t]); }
      const rate = pace / active.length / 86400, ends = active.map(([, left, start]) => Math.max(t, start) + left / rate), end = Math.min(...ends), first = ends.indexOf(end);
      for (const a of active) a[1] = Math.max(0, a[1] - Math.max(0, end - Math.max(t, a[2])) * rate);
      out[active[first][0]] = end;
      active.splice(first, 1);
      t = end;
    }
    return out;
  }

  /** `ids` after the presses of `ops` [[id, "top" | "up" | "down"]]; one for a topic that isn't there is passed over. */
  function moved(ids, ops) {
    const out = [...ids];
    for (const [id, how] of ops) {
      const k = out.indexOf(id);
      if (k < 0) continue;
      out.splice(k, 1);
      out.splice(how === "top" ? 0 : how === "up" ? Math.max(0, k - 1) : k + 1, 0, id);
    }
    return out;
  }

  const AT_MOST = 8; // changes, and topics that wait, named before "and N more"

  /** Moving in the queue. `topics`: every topic, {id, title, state, place, walk?, waiting?, hidden?}; `walk` is [due, steps, pace, side] as
   *  `times` in core/pace.py gives it, null when it isn't told. `hidden`: the screen doesn't have it (a private one on the phone). With one of
   *  those in progress or planned no day is said: it would be another one after Save. `draft`: {was: the planned ids when Move was pressed, ops}.
   *  Now in ms. -> {order, was, changed, note: what became of the order meanwhile or "", rows: [{id, nr, title, day, was, moved}], changes: the
   *   rows whose day changes, says: the sentences about what it changes and what waits for one moved down}. */
  function moving(topics, draft, now) {
    const planned = topics.filter((t) => t.state === "planned" && !t.begins && !t.hidden).sort((a, b) => a.place - b.place), of = new Map(topics.map((t) => [t.id, t]));
    const ids = planned.map((t) => t.id), order = moved(ids, draft.ops), changed = order.join() !== ids.join();
    const [, , pace, side] = topics.find((t) => t.walk)?.walk ?? [];
    const untold = topics.some((t) => (t.state === "works" || t.state === "planned") && (t.hidden || t.walk === null));
    const row = (t) => (t.walk ? [[t.id, t.walk[0], t.walk[1]]] : []);
    const running = topics.filter((t) => t.state === "works" || t.begins).flatMap(row);
    const days = (list) => {
      const done = pace && !untold ? walkOf({ pace, side }, [...running, ...list.map((id) => of.get(id)).flatMap(row)], now / 1000) : {};
      return (id) => (done[id] ? dayOfGuess(done[id], now) : "");
    };
    const is = days(order), was = days(ids);
    const rows = order.map((id, i) => ({ id, nr: i + 1, title: of.get(id).title, day: is(id), was: was(id), moved: ids[i] !== id })), changes = rows.filter((r) => r.day !== r.was);
    const waits = order.filter((id, i) => i > ids.indexOf(id)).flatMap((id) => {
      const title = of.get(id).title;
      return topics.filter((t) => t.state === "blocked" && !t.hidden && (t.waiting?.on === title || t.waiting?.on?.startsWith(`${title}, `)))
        .map((t) => `${t.title} waits for ${title}, so it comes later too.`);
    });
    const some = (all, rest) => [...all.slice(0, AT_MOST), ...(all.length > AT_MOST ? [`and ${all.length - AT_MOST} ${rest}`] : [])];
    const says = !changed ? [`Move a topic. ${untold ? "The days come after Save." : "Here you see what it changes."}`]
      : [...(!pace ? ["The order changes."] : untold ? ["The order changes. The days come after Save."] : changes.length ? some(changes.map((c) => `${c.title}: ${c.day}, was ${c.was}`), "more") : ["The order changes; every day stays the same."]),
        ...some(waits, "more wait")];
    const gone = draft.was.filter((id) => !ids.includes(id)).map((id) => of.get(id)?.title ?? "a topic"), fresh = ids.filter((id) => !draft.was.includes(id)).map((id) => of.get(id).title);
    const how = [gone.length && `${gone.join(", ")} ${gone.length === 1 ? "isn't" : "aren't"} planned any more`, fresh.length && `${fresh.join(", ")} ${fresh.length === 1 ? "is" : "are"} new`].filter(Boolean).join("; ")
      || (draft.was.join() !== ids.join() && "somebody moved topics");
    return { order, was: ids, changed, note: how ? `The order changed meanwhile: ${how}.` : "", rows, changes, says };
  }

  /** The topics that wait, in three groups: {date, after, open}. One that waits for another topic and for a date is there for the topic: it is
   *  over at the first of the two. `waiting`: as `glance` in core/topics.py gives it. */
  function waitsOf(topics) {
    const all = topics.filter((t) => listed(t) === "blocked"), of = (t) => t.waiting ?? {};
    return { date: all.filter((t) => !of(t).on && of(t).until).sort((a, b) => (of(a).until < of(b).until ? -1 : of(a).until > of(b).until ? 1 : 0)),
      after: all.filter((t) => of(t).on), open: all.filter((t) => !of(t).on && !of(t).until) };
  }
  const WAITS = [["date", "Back on a date"], ["after", "After another topic"], ["open", "Without a date"]];
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const dayOf = (date) => `${MONTHS[date.slice(5, 7) - 1]} ${+date.slice(8, 10)}`; // toLocaleDateString for each line is more than Herdr lets a draw take
  const firstBack = (topics) => topics.filter((t) => listed(t) === "blocked").map((t) => t.waiting?.until).filter(Boolean).sort()[0];
  /** "first back <day> · 4 without a date", or "" if there is nothing to say. One that came without `waiting` (a private one on the phone) isn't counted as without. */
  function waitWords(topics) {
    const first = firstBack(topics), open = waitsOf(topics).open.filter((t) => t.waiting).length;
    return [first && `first back ${dayOf(first)}`, open && `${open} without a date`].filter(Boolean).join(" · ");
  }
  /** Of a project whose topics all wait, on its line in the list: the day the first is back. */
  const backWords = (topics) => { const first = firstBack(topics); return first ? `back ${dayOf(first)}` : "no date"; };
  /** The topics that wait as they are drawn: [{name, rows: [{topic, words, day}]}]: for what and why, and the day it is back. Those without `waiting` come last, under no name. */
  function waitGroups(topics) {
    const all = waitsOf(topics), row = (key) => (t) => {
      const { why, on, until } = t.waiting ?? {}, day = until ? dayOf(until) : "";
      return { topic: t, words: t.waiting ? [on && `after ${on}${day ? `, or ${day}` : ""}`, why].filter(Boolean) : [t.line].filter(Boolean), day: key === "date" ? day : "" };
    };
    const told = WAITS.map(([key, name]) => ({ name, rows: all[key].filter((t) => t.waiting).map(row(key)) }));
    return [...told, { name: "", rows: all.open.filter((t) => !t.waiting).map(row("open")) }].filter((g) => g.rows.length);
  }

  // --- what one folded line says beside its name and number, on every screen ---
  const cut = (text, n) => (text.length > n ? `${text.slice(0, n - 1)}…` : text);
  /** Of a state's topics, in their order. */
  function stateTail(state, topics) {
    if (!topics.length) return "";
    if (state === "planned") return `next: ${cut(topics[0].title, 60)}`;
    if (state === "blocked") return waitWords(topics);
    const n = state === "done" ? topics.filter((t) => t.signed === 0).length : 0;
    return n ? `${n} to sign off` : "";
  }
  const taskWords = (todo, back) => [todo && `${todo} to do`, back && `${back} in the backlog`].filter(Boolean).join(" · ");
  const DUE_SHOWN = 3; // more due tasks than this are one line
  const ALL_SHOWN = 5; // of what needs the user, under All projects; the rest is one line with its number
  /** An answer of the user's that nothing came back to: Messages folds these. One that never arrived isn't one. `came_too`: of a private one on the phone, a reply did. */
  const quietAnswer = (m) => m.kind === "answer" && m.came !== undefined && !m.came && m.state !== "ended"; // no `came` at all: the phone isn't told of a private one, so it stays a line
  const isLate = (t, today) => [t.due, t.deadline].some((d) => d && d.slice(0, 10) < today);
  const lateWords = (n) => (n ? `${n} late` : "");
  const FINISHED = "Finished, last 7 days";
  const TASK_STATES = { doing: "Doing", todo: "To do", waiting: "Waiting", backlog: "Backlog" }; // the groups of all other tasks, in this order

  // --- what the user said on a card, a result or a project, and the reply, on every screen ---
  const byUser = (m) => m.you ?? m.who !== "claude"; // the phone's list says `you`, the Mac's `who`
  /** A thread, oldest first, in two: `now`, the user's last words and what came back, which stand open, and what was said `before`. */
  function spoken(thread) {
    let at = thread.length - 1;
    while (at > 0 && !byUser(thread[at])) at--;
    return { before: thread.slice(0, Math.max(0, at)), now: thread.slice(Math.max(0, at)) };
  }
  /** What stands under the user's last words while there is no reply: that one comes here, or why none does. */
  const awaits = (thread) => { const last = thread[thread.length - 1]; return !last || !byUser(last) ? "" : last.slow ? "It has your words, no reply yet." : "none" in last ? ["No answer came.", last.none].filter(Boolean).join(" ") : "Being answered. The reply comes here."; };
  /** On the line of what has a reply the user hasn't answered: first that, then what it says anyway. `result`: of one they said wasn't right. */
  const lineWords = (words, { replied, result } = {}) => [replied && "replied", result && "you said: not right", words].filter(Boolean).join(" · ");
  /** Where a line of Messages or the search opens, if not on a page of its own: where it was written. {card, topic, project}, each null if it isn't that. */
  const askedAt = (m) => (m.asked ? { card: m.asked.card, topic: m.asked.topic, project: m.asked.card || m.asked.topic ? null : m.project ?? "", ...(!m.asked.card && (m.asked.talk ?? m.talk) && { talk: m.asked.talk ?? m.talk }) } : null);
  /** Is there a reply here that the user hasn't read? `read`: up to when this talk was (`marked` in core/talks.py); without it `since`, the look at its page. */
  const unread = (x, since) => {
    const at = x.reply_at || (x.kind === "reply" ? x.at : x.came?.at), after = x.read ?? since;
    return !!at && !!after && Date.parse(at) > Date.parse(after);
  };
  // --- a question from the box on top of Messages (`box`, `task-session topic ask - "words"`), for every screen ---
  const ASK_WAY = "On its way… usually about half a minute, 2 minutes at most.";
  /** What stands under the user's words in the list until the talk is opened once, or null: {words} and, of a reply, {reply}; `again`: it
   *  failed, so Send again goes under it. `m`: a line of Messages, or a row of a page. */
  const boxUnder = (m) => {
    if (!m.box) return null;
    if (m.state === "way") return { words: ASK_WAY };
    if (m.state === "slow") return { words: sayWords(m) };
    if (m.state === "none") return m.read && Date.parse(m.read) > Date.parse(m.at) ? null : { words: sayWords(m), again: true };
    return unread(m) ? { reply: m.reply ?? m.came?.text ?? m.came ?? "", words: needsWords(m) } : null;
  };
  /** The time of the newest question from the box in this talk that got no answer, if nobody has opened the talk since, or "": opening it is reading that. */
  const toRead = (rows) => rows.filter((x) => boxUnder(x)?.again).map((x) => x.at).sort().at(-1) ?? "";
  /** The number beside Messages: the talks from that box with a reply that wasn't opened. */
  const boxNew = (rows) => new Set((rows ?? []).filter((m) => m.box && unread(m)).map((m) => m.talk ?? m.of ?? m.id)).size;
  /** Messages' lines, newest first, as talks: of the lines of one talk (`talk`, core/talks.py) only the newest, with what the talk began with (`began`),
   *  the newest words (`newest`) and `fresh` for the blue dot. A talk of one line stays that line. */
  function talkHeads(rows) {
    const out = new Map();
    for (const m of rows) {
      const id = m.talk ?? m.id, t = out.get(id) ?? out.set(id, { head: m, fresh: false, n: 0 }).get(id);
      t.began = m;
      t.n++;
      t.fresh ||= unread(m);
    }
    return [...out.values()].map(({ head, began, fresh, n }) => (n === 1 && !fresh ? head
      : { ...head, ...(n > 1 && { began: began.text, newest: head.came?.text ?? head.came ?? head.text }), ...(fresh && { fresh }) }));
  }
  /** What became of a message, in a list's words, on every screen. The code that has the record says which it is (`stands` in core/answers.py); "" for one it says nothing of. */
  const SAID = { saved: "not picked up yet", held: "held", sent: "handed over", arrived: "no answer yet", answered: "answered", dealt: "dealt with", way: "on its way", slow: "no reply yet", none: "no answer came", ended: "ended, no answer", closed: "task closed", refused: "not used" };
  const saidWord = (m) => SAID[m.state] ?? "";
  /** At the foot of a card: what the session looked at before it asked. */
  const lookedAt = (c) => (c.looked ? `Looked at first: ${c.looked}` : "");
  const newTopic = (title) => `Your new topic: ${title} ›`;

  // --- talks (core/talks.py): what the user wrote and what came back, as every screen draws it ---
  /** What is said under the user's words while there is no reply, or "". */
  const sayWords = (x) => (x.state === "way" ? "On its way…" : x.state === "slow" ? "It has your words, no reply yet" : x.state === "none" ? ["No answer came.", x.why].filter(Boolean).join(" ") : "");
  const needsWords = (x) => (x.needs ? `This needs work done: ${x.needs}${x.did ? "" : x.desk === true ? ". The front desk has it." : x.desk === false ? ". The front desk gets it when it opens." : ""}` : "");
  /** On a talk's line in a list: the last thing the front desk did with it, or "". `did`, `nothing` and `send`: `talked` in core/talks.py. */
  const didWords = (x) => { const d = x.did?.[x.did.length - 1]; return d ? [d.words, d.title].filter(Boolean).join(" ") : ""; };
  /** The rows of a page, talk by talk, the one written in last first. A row without `talk` (an older Mac) is a talk of its own. */
  function talks(rows) {
    const out = new Map(), at = (x) => x.reply_at || x.replied_at || x.at || "";
    for (const x of rows ?? []) {
      const id = x.talk ?? x.of ?? x.id ?? `${x.at} ${x.text}`, t = out.get(id) ?? out.set(id, { id, rows: [], last: "" }).get(id);
      t.rows.push(x);
      if (at(x) > t.last) t.last = at(x);
    }
    return [...out.values()].sort((a, b) => (a.last < b.last ? 1 : a.last > b.last ? -1 : 0));
  }

  const OVER = ["done", "signed"];
  const UNSAID = "Not said yet whether it is live"; // of one that is done, until the front desk wrote what came out
  /** A topic as a thing of its own once it is done: signed off or not, since when, and what came out. `t`: as `glance` in core/topics.py gives it. */
  function doneOf(t) {
    if (t.state !== "done" || !("signed" in t)) return { status: t.state === "idea" ? "idea" : listed(t) }; // "idea" stays a view's filter, listed with the planned. Without it: private on the phone, or from a Mac that is older than this
    const { text, see } = t.came_out ?? {};
    return { status: t.signed ? "signed" : "done", at: new Date((t.signed || t.ended) * 1000).toISOString(), out: text ?? UNSAID, see: see ?? "",
      raw_id: t.id, said: t.came_out ? Math.max(t.ended, t.came_out.at) : 0, hidden: !!t.private, kept: keptOf(t) };
  }

  /** Of a topic's line: are the plan and the picture the user decided on there to look at? */
  function keptOf(t) {
    const has = (kind) => (t.decided ?? []).some((d) => d.kind === kind && d.kept);
    const both = [has("plan") && "plan", has("picture") && "picture"].filter(Boolean).join(" and ");
    return both && `${cap(both)} kept`;
  }

  const LOST = { gone: "the page wasn't there any more", big: "the page is over 5 MB", changed: "the page changed after your yes" };
  /** What the user decided on, as rows: {id, kind, head, sub, at, opens, url}. `opens`: its text is there. `phone`: what isn't there is on the Mac. */
  function decidedOf(t, phone = false) {
    return (t.decided ?? []).map((d) => {
      const said = d.said && `You said: ${d.said}`, row = { id: d.id, kind: d.kind, at: d.at, opens: false, url: "" };
      if (d.kind === "picture") return d.why ? { ...row, head: `The picture wasn't kept: ${LOST[d.why] ?? "it couldn't be"}`, sub: d.text }
        : { ...row, head: "The picture you picked", sub: [d.text, !d.url && (phone ? "On the Mac" : "It isn't on this Mac any more")].filter(Boolean).join(". "), url: d.url };
      if (d.kept) return { ...row, head: "The plan you approved", sub: said, opens: true };
      return phone ? { ...row, head: "The plan you approved", sub: ["On the Mac", said].filter(Boolean).join(". ") }
        : { ...row, head: "The note of the plan you approved, as it is now", sub: said, opens: true };
    });
  }

  /** "OK to all" beside a group's name: {n, label, of: [{project, until, ids}]}, or null where there is no more than one to sign, or more than a press
   *  carries. It names each one it signs, so none that isn't on the screen is; core/topics.py `all_ok` has the rest of the rule. `list`: those of the group
   *  that are shown; `all`: everything there is. */
  function allOk(list, all) {
    const waits = (x) => x.what === "topic" && x.status === "done" && !x.hidden && !!x.said, mine = list.filter(waits), of = new Map(), n = mine.length;
    for (const x of mine) {
      const p = of.get(x.project) ?? of.set(x.project, { project: x.project, until: 0, ids: [] }).get(x.project);
      p.until = Math.max(p.until, x.said);
      p.ids.push(x.raw_id);
    }
    if (n < 2 || n > 200) return null;
    const more = all.filter((x) => waits(x) && of.has(x.project)).length > n;
    return { n, label: `OK to ${more ? "these" : "all"} ${n}`, of: [...of.values()] };
  }

  const NOUN = { "": "Everything to do", project: "Projects", topic: "Topics", asks: "Questions, plans and things to try", plan: "Plans", question: "Questions", try: "Things to try", task: "Tasks",
    message: "Messages", result: "What came out in the last week", work: "Topics and sessions" };
  const THAT = { needs: "that need you", stopped: "that stopped", works: "in progress", blocked: "that wait", planned: "that are planned", idea: "with no plan yet", tasks: "with only tasks", nothing: "with nothing open", done: "that are done", signed: "that you signed off" };
  /** {label: name} of the five old areas: what `areas` is where no screen hands in a list of its own (`core.areas.known`). */
  const FIVE = Object.fromEntries(AREAS.map((a) => [a, a[0].toUpperCase() + a.slice(1)]));

  /** The view as a sentence. `names`: {label: a project's name}. */
  function words(view, names = {}, areas = FIVE) {
    const one = statuses(view.what).length < 2, approve = view.what === "plan" || view.status === "needs" && view.step === "plan";
    const w = [NOUN[view.what]];
    if (approve) w.push("waiting for your approval");
    else {
      if (view.status && !one) w.push(view.what ? THAT[view.status] : THAT[view.status].replace(/need|wait/, "$&s").replace(" are ", " is "));
      if (view.step) w.push(`at ${STEPS[view.step]}`);
    }
    if (view.project) w.push(view.project !== ACTIVE ? (view.what === "project" ? `called ${names[view.project] ?? view.project}` : `in ${names[view.project] ?? view.project}`) : view.what === "project" ? "with an active note" : "in active projects");
    if (view.area) w.push(areas[view.area] ? `in ${areas[view.area]}` : `in ${cap(view.area)} (that area isn't there)`);
    if (view.due) w.push(`due ${DUE[view.due]}`);
    if (view.place) w.push(PLACES[view.place]);
    if (view.minutes) w.push(`of ${view.minutes} minutes or less`);
    const how = [view.show && "with the last result", view.order && ORDERS[view.order], !["none", "work"].includes(view.group) && `grouped ${GROUPS[view.group]}`].filter(Boolean);
    return [w.join(" "), ...how].join(", ");
  }

  /** The picks that mean something for this view: [{key, name, now, options: [{label, set, on}]}]. `set` is what a press changes; pass
   *  `tidy({...view, ...set})`. A row with one answer isn't there. `projects`: [{project, name}], those that can be named. `steps`: the step is a
   *  row of its own, for a screen that shapes views; else it is one of the states, "Waiting for approval". */
  function picks(view, projects = [], { steps = false, areas = FIVE } = {}) {
    const may = allowed(view.what, view), out = [];
    const row = (key, name, options) => {
      if (options.length < 2) return;
      const list = options.map(([label, set]) => ({ label, set, on: Object.entries(set).every(([k, v]) => view[k] === v) }));
      out.push({ key, name, options: list, now: list.find((o) => o.on)?.label ?? "" });
    };
    const each = (key, names) => may[key].map((v) => [names(v), { [key]: v }]);
    row("what", "What", WHATS.map(([k, label]) => [label, { what: k }]));
    const known = projects.some((p) => p.project === view.project) || !view.project || view.project === ACTIVE ? projects : [...projects, { project: view.project, name: view.project }];
    row("project", "Project", [["all", { project: "", area: "" }], ["active ones", { project: ACTIVE, area: "" }], ...Object.entries(areas).map(([a, name]) => [`${name} (area)`, { project: "", area: a }]), ...known.map((p) => [p.name, { project: p.project, area: "" }])]);
    // a plan has one state and a question too: nothing to pick
    const alone = steps ? {} : { step: "" };
    if (statuses(view.what).length > 1) row("status", "State", [["any", { status: "", ...alone }], ...(!steps && may.step.includes("plan") ? [["Waiting for approval", { status: "needs", step: "plan" }]] : []),
      ...statuses(view.what).map((s) => [statusWord(view.what, s), { status: s, ...alone }])]);
    // of what isn't a topic only a plan has a step, and that is Plan
    if (steps && view.what !== "plan") row("step", "Step", may.step.filter((s) => !s || s === "plan" || s === view.step || kinds(view.what).includes("topic")).map((s) => [STEPS[s] ?? "any", { step: s }]));
    row("due", "Due", each("due", (v) => DUE[v] ?? "any time"));
    row("place", "Where", each("place", (v) => PLACES[v] ?? "anywhere"));
    row("minutes", "Time", each("minutes", (v) => (v ? `${v} min or less` : "any")));
    row("show", "Line shows", each("show", (v) => (v ? "the last result" : "the usual")));
    row("group", "Group", each("group", (v) => GROUPS[v]));
    row("order", "Order", each("order", (v) => ORDERS[v]));
    return out;
  }

  // --- how many each choice gives, so that a drop-down can leave out those with nothing. "Line shows", Group and Order leave nothing out ---

  const COUNTED = ["what", "project", "status", "step", "due", "place", "minutes", "priority", "topic"];

  /** The number of each choice of a row of `picks`, the other picks as they are. `count(view)`: how many things it shows, null: not to be said.
   *  `whole`: the view as the screen keeps it. */
  const numbers = (row, view, count, whole = tidy) => row.options.map((o) => (COUNTED.includes(row.key) ? count(whole({ ...view, ...o.set })) : null));

  /** The choices to offer: [{set, on, i, label}] with `i` its place among all of them, and `more` if some are held back. The first is "everything" and
   *  the picked one says what is picked: both always stand. `n`: `numbers`, or null. `all`: "Show all" was pressed. */
  function offered(row, n, all) {
    const short = (label) => (label.length > 60 ? `${label.slice(0, 59)}…` : label);
    const some = row.options.map((o, i) => ({ ...o, i, label: `${short(o.label)}${n?.[i] == null ? "" : ` · ${n[i]}`}` })).filter((o) => all || !o.i || o.on || n?.[o.i] !== 0);
    return { some, more: some.length < row.options.length };
  }

  // --- the jobs that run by themselves: in what order and in which words, on both screens ---

  const JOB_GROUPS = [["review", "Reviews"], ["tell", "Tell you something"], ["do", "Do something for you"], ["keep", "Keep it running"], ["mac", "On the Mac"]];
  const JOB_FOLDED = ["keep", "mac"];
  const JOB_BAD = { failed: "Failed", undelivered: "Ran, but couldn't deliver", behind: "Behind schedule" };
  const MAC_AWAY = 300; // and `JOBS_FRESH` in bin/gi: // seconds without a word from a Mac that says something each minute
  const WEEK = ["Sundays", "Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays"];
  const MONTH = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const clock = (d) => `${d.getHours()}:${String(d.getMinutes()).padStart(2, "0")}`;
  const nth = (n) => `${n}${["th", "st", "nd", "rd"][n % 100 >= 11 && n % 100 <= 13 ? 0 : n % 10] ?? "th"}`;
  const count = (n) => `${n} job${n === 1 ? "" : "s"}`;

  /** A cron line in words; what isn't one of the usual shapes stays as it is. */
  function jobWhen(when) {
    const m = /^(\S+) (\S+) (\S+) (\S+) (\S+)$/.exec(when ?? "");
    if (!m || m[4] !== "*") return when ?? "";
    const [, min, hour, date, , day] = m;
    const every = /^\*\/(\d+)$/.exec(min);
    if (hour === "*" && date === "*" && day === "*") {
      if (every) return every[1] === "1" ? "every minute" : `every ${every[1]} minutes`;
      return /^\d+$/.test(min) ? "every hour" : when;
    }
    if (!/^\d+$/.test(min) || !/^\d+(,\d+)*$/.test(hour)) return when;
    const at = hour.split(",").map((h) => `${+h}:${min.padStart(2, "0")}`).join(", ");
    if (date === "*" && day === "*") return `every day ${at}`;
    if (date === "*" && day === "1-5") return `weekdays ${at}`;
    if (date === "*" && WEEK[+day]) return `${WEEK[+day]} ${at}`;
    return /^\d+$/.test(date) && day === "*" ? `monthly on the ${nth(+date)}, ${at}` : when;
  }

  function jobLast(last, now) {
    if (!last) return "not run yet";
    const ago = now - last;
    if (ago < 60) return "just now";
    if (ago < 3600) return `${Math.floor(ago / 60)} minute${ago < 120 ? "" : "s"} ago`;
    const then = new Date(last * 1000), today = new Date(now * 1000);
    const before = new Date(today.getFullYear(), today.getMonth(), today.getDate() - 1);
    if (then.toDateString() === today.toDateString()) return `today ${clock(then)}`;
    return then.toDateString() === before.toDateString() ? `yesterday ${clock(then)}` : `${MONTH[then.getMonth()]} ${then.getDate()}`;
  }

  const money = (d) => (d < 0.01 ? "under 1¢" : d < 1 ? `${Math.round(d * 100)}¢` : `$${d.toFixed(2)}`);
  /** The line under a job's name: when it runs, or what is wrong with it. */
  const jobState = (j) => (j.status === "off" ? "Off" : JOB_BAD[j.status] ? `${JOB_BAD[j.status]}${j.error ? `: ${j.error}` : ""}` : jobWhen(j.when));

  /** When it ran, beside its name: nothing for one that ran and keeps no time. */
  const jobRan = (j, now) => (j.last || j.status === "new" ? jobLast(j.last, now) : "");

  // Run now, Turn off, Turn on: what a job's `press` allows, decided on Hermes. Off asks once more. How often: `jobStarts`.
  const JOB_BUTTONS = [["run", "Run now"], ["pause", "Turn off"], ["resume", "Turn on"], ["back", "Bring it back"],
    ["off", "Off"], ["ask", "Ask me"], // a look for news
    ["hour", "Every hour"], ["day", "Every day"], ["week", "Every week"]]; // how often: the ones it isn't on now
  const JOB_SURE = { ask: "It won't run by itself until you turn it on again.", yes: "Yes, turn it off", no: "Keep it on" };
  // The reviews the front desk starts, by their ids (core/reviews.py): from a dollar on a run is asked once more. [the word, the button, the second yes]
  const REVIEW_RUNS = {
    "speed-look": { costs: "not measured yet, $5 at most", buttons: [["review", "Run now · $5 at most", "Yes, run it · it uses your plan, $5 at most"]] },
    "monthly-review": { costs: "$4 to $9 a run, $10 at most", buttons: [["review", "Run now · $4 to $9", "Yes, run it · it uses your plan, $10 at most"],
      ["review-tonight", "Run tonight", "Yes, tonight · it uses your plan, $10 at most"]] },
    "stale-look": { costs: "not measured yet, $3 at most", buttons: [["review", "Run now · $3 at most", "Yes, run it · it uses your plan, $3 at most"],
      ["review-off", "Turn off"], ["review-on", "Turn on"]] },
  };
  const reviewRuns = (j) => REVIEW_RUNS[j.id.split(":").pop()];
  const priced = (j, what, words) => (what === "run" && j.group === "review" && j.cost ? `${words} · about ${money(j.cost.run)}` : words);
  // what "What starts it" has a button for isn't in the row above it: on and off, and of a job with `often` its kinds
  const IN_BOX = (j, what) => what === "pause" || what === "resume" || !!j.often?.word && j.often.kinds.includes(what);
  const jobButtons = (j) => [...JOB_BUTTONS.filter(([what]) => j.press?.includes(what) && !IN_BOX(j, what)).map(([what, words]) => [what, priced(j, what, words)]),
    ...(reviewRuns(j)?.buttons.filter(([what]) => j.press?.includes(what)).map(([what, words]) => [what, words]) ?? [])];
  /** What is asked once more before `what` is done: {ask, yes, no}, or nothing. */
  function jobSure(j, what) {
    if (what === "pause") return j.stop ? { ...JOB_SURE, ask: j.stop } : JOB_SURE;
    const yes = reviewRuns(j)?.buttons.find(([word]) => word === what)?.[2];
    return yes ? { ask: "", yes, no: "No" } : undefined;
  }

  // --- what starts a job, and how often: a choice in plain parts (`core/often.py` makes its cron line and checks it) ---

  const HOW_OFTEN = { min: "Every few minutes", hour: "Every hour", day: "Every day", days5: "Weekdays", week: "Every week", month: "Every month" };
  const QUARTERS = [0, 15, 30, 45];
  const SURE_FROM = 5; // dollars more a month from which Save asks once more
  const two = (n) => String(n).padStart(2, "0");
  const runsAMonth = (c) => ({ min: () => 43200 / c.every, hour: () => 720, day: () => 30 * c.hours.length, days5: () => 21.7 * c.hours.length,
    week: () => 4.35, month: () => 1 })[c.kind]();
  const alike = (a, b) => JSON.stringify(a) === JSON.stringify(b);

  /** "What starts it" of an opened job, or nothing: {clock, change, back: {words, send, sure} or null, state, press: [what, words] or null, why}.
   *  `back.send` is `jobSend`'s; `back.sure`: what the second yes says where going back costs more. */
  function jobStarts(j) {
    const on = ["pause", "resume"].find((what) => j.press?.includes(what)), how = j.press?.includes("often") ? j.often : null;
    if (!on && !how && !j.why) return null;
    let back = null;
    if (how?.usual && how.usual_line && !alike(how.now, how.usual)) {
      const more = jobPrice(j, how.usual)[1];
      back = { words: `Back to how it came: ${jobWhen(how.usual_line)}`, send: jobSend(j, how.usual), sure: more >= SURE_FROM ? `Yes, ${money(more)} a month more` : null };
    }
    return { clock: j.when ? `The clock: ${jobWhen(j.when)}${how && !how.now ? " (as it is now)" : ""}` : "", change: !!how, back,
      state: on ? (j.sent ? `To be turned ${j.sent === "pause" ? "off" : "on"}` : on === "resume" ? "It is off" : "It is on") : "", press: on ? [on, on === "resume" ? "Turn on" : "Turn off"] : null, why: j.why ?? "" };
  }

  /** The choice a kind starts from when it is picked: the times the job has, where that kind has such a part. */
  function jobPick(j, draft, kind) {
    const how = j.often, had = draft ?? how.now ?? how.usual ?? {}, usual = how.usual ?? {};
    const minute = had.minute ?? usual.minute ?? 0, hours = had.hours ?? usual.hours ?? [8];
    if (how.word) return { kind };
    if (kind === "min") return { kind, every: had.every ?? usual.every ?? how.mins[0] };
    if (kind === "hour") return { kind, minute };
    if (kind === "day" || kind === "days5") return { kind, hours: [...hours], minute };
    if (kind === "week") return { kind, day: how.only_day ?? had.day ?? usual.day ?? 1, hours: [hours[0]], minute };
    return { kind: "month", date: had.date ?? usual.date ?? 1, hours: [hours[0]], minute };
  }

  /** The choice the editor opens on: the one in force, else how it came, else the first kind it may have. */
  const jobDraft = (j) => j.often.now ?? j.often.usual ?? jobPick(j, null, j.often.kinds[0]);

  /** `draft` with one part changed: `key` is "every", "minute", "day", "date" or "hours" (then `at` is which of the times). */
  function jobSet(draft, key, value, at) {
    if (key !== "hours") return { ...draft, [key]: value };
    return { ...draft, hours: [...new Set(draft.hours.map((h, i) => (i === at ? value : h)))].sort((a, b) => a - b) };
  }
  const jobAddTime = (draft) => {
    const last = draft.hours.at(-1), free = [...Array(24).keys()].map((n) => (last + n + 1) % 24).find((h) => !draft.hours.includes(h));
    return { ...draft, hours: [...draft.hours, free].sort((a, b) => a - b) };
  };
  const jobDropTime = (draft, at) => ({ ...draft, hours: draft.hours.filter((_, i) => i !== at) });

  /** What a run costs, as a choice would change it: [words, dollars more a month]. */
  function jobPrice(j, draft) {
    if (!j.ai) return ["Free: it uses no AI.", 0];
    if (j.asks === "when there is something") return [j.cost ? "Looking more often costs next to nothing: it asks the AI only when there is something new."
      : "Not measured yet. It asks the AI only when there is something new, so looking more often should cost about the same.", 0];
    if (!j.cost) return ["Not measured yet.", 0];
    const now = j.often.now, off = j.status === "off", then = j.cost.run * runsAMonth(draft);
    const was = now ? j.cost.run * runsAMonth(now) : j.cost.month;
    const words = alike(now, draft) ? `About ${money(j.cost.run)} a run, ${money(then)} a month.`
      : `About ${money(j.cost.run)} a run: ${money(then)} a month${off ? "" : `, now ${money(was)}`}.`;
    return [words, then - (off ? 0 : was)];
  }

  /** The editor under "What starts it". `sure`: Save was pressed once and the price asks for a second yes.
   *  -> {kinds: [[kind, words, picked]], picks: [{key, at, label, value, options: [[value, words]], drop}], add, price, dear, notes,
   *      save: words or null where nothing would change, ask: a press on `save` only asks}. */
  function jobEditor(j, draft, sure) {
    const how = j.often, opts = (list, words) => list.map((v) => [v, words(v)]);
    const own = (key) => [how.now?.[key], how.usual?.[key]].filter((v) => v != null);
    const picks = [];
    if (!how.word) {
      if (draft.kind === "min") picks.push({ key: "every", label: "Every", value: draft.every, options: opts([...new Set([...how.mins, ...own("every")])].sort((a, b) => a - b), (v) => `${v} minutes`) });
      if (draft.kind === "week" && how.only_day == null) picks.push({ key: "day", label: "Day", value: draft.day, options: opts([0, 1, 2, 3, 4, 5, 6], (v) => DAYS[v]) });
      if (draft.kind === "month") picks.push({ key: "date", label: "Date", value: draft.date, options: opts([...new Set([...Array.from({ length: 28 }, (_, i) => i + 1), ...own("date")])].sort((a, b) => a - b), nth) });
      (draft.hours ?? []).forEach((h, at) => picks.push({ key: "hours", at, label: at ? "and" : "at", value: h, drop: draft.hours.length > 1,
        options: opts([...Array(24).keys()], (v) => `${v}:${two(draft.minute)}`) }));
      if (draft.minute != null) picks.push({ key: "minute", label: "Minutes past the hour", value: draft.minute, options: opts([...new Set([...QUARTERS, ...own("minute")])].sort((a, b) => a - b), two) });
    }
    const [price, more] = jobPrice(j, draft), ask = more >= SURE_FROM;
    return { kinds: how.kinds.map((k) => [k, HOW_OFTEN[k], draft.kind === k]), picks, add: !how.word && (draft.kind === "day" || draft.kind === "days5") && draft.hours.length < 6,
      price, dear: ask, notes: [j.why, j.told].filter(Boolean), ask: ask && !sure,
      save: alike(how.now, draft) ? null : ask && sure ? `Yes, ${money(more)} a month more` : "Save" };
  }
  /** What is sent for a choice: [the button's word, the choice or nothing]. */
  const jobSend = (j, draft) => (j.often.word ? [draft.kind] : ["often", draft]);

  /** What is going on with a review that was pressed: what the Mac says of it (`j.desk`), else what waits on the server (`asked`). */
  function doing(mac, asked, now, away) {
    if (mac?.desk === "runs") return `Runs since ${jobNext(mac.since, now).replace(/^today /, "")}`;
    if (mac?.desk) return mac.desk === "tonight" ? "Planned for tonight" : "Sent to the front desk";
    if (asked?.state === "waiting") return away ? "Waits for the Mac. It is sent when the Mac wakes." : "Saved. The Mac takes it within a minute.";
    if (asked?.state === "unused") return { ran: "Not sent: it was started meanwhile.", busy: "Not sent: it runs or is sent already." }[asked.why] ?? "Not sent: the Mac couldn't take it. Press again.";
  }

  /** A Mac's own job with what was pressed on it here, as `asked` says of it: what waits there, or why it wasn't done. While an on or off
   *  waits, the button is the one that takes it back; while a time waits, the picker stands on it. */
  function onMac(j, asked, away) {
    if (!asked) return j;
    if (asked.state === "unused") return { ...j, doing: { changed: "Not saved: it was changed meanwhile.", running: "Not saved: it is running now." }[asked.why]
      ?? "Not saved: the Mac couldn't do it. Look at the job and press again." };
    const press = asked.on ? (j.press ?? []).map((w) => (w === "pause" || w === "resume" ? (asked.on === "pause" ? "resume" : "pause") : w)) : j.press;
    return { ...j, press, ...(asked.on && { sent: asked.on }), ...(asked.often && j.often && { often: { ...j.often, now: asked.often } }),
      doing: away ? "Waits for the Mac. It is saved there when the Mac wakes." : j.running ? "Sent. It is running now, so the Mac does it after this run." : "Sent. The Mac takes it within a minute." };
  }

  // the reviews in the order they were planned in; one that isn't here comes after them
  const REVIEW_ORDER = ["weekly-checkin", "gmail-audit", "mac-com.global-inbox.cost-facts", "speed-look", "monthly-review", "stale-look"];
  const reviewPlace = (j) => { const n = REVIEW_ORDER.indexOf(j.id.split(":").pop()); return n < 0 ? REVIEW_ORDER.length : n; };
  /** What came of a review, as its newest note says it. */
  const jobSaid = (j) => { const b = j.before?.[0]; return !b ? "" : b.line || (b.failed ? "Failed" : b.note ? "open the note" : ""); };
  /** What ran before, as shown: [{when, words, note, failed}]. A review's newest is "what came of it", so it isn't said again. */
  const jobBefore = (j, now) => (j.before ?? []).slice(j.group === "review" ? 1 : 0).map((b) => ({ when: b.at ? jobLast(b.at, now) : "", note: b.note, failed: b.failed,
    words: b.line || (b.failed ? "failed" : b.note ? "open the note" : "") }));

  function jobNext(next, now) {
    const then = new Date(next * 1000), today = new Date(now * 1000);
    const after = new Date(today.getFullYear(), today.getMonth(), today.getDate() + 1);
    const day = then.toDateString() === today.toDateString() ? "today" : then.toDateString() === after.toDateString() ? "tomorrow" : `${WEEK[then.getDay()].slice(0, -1)}, ${MONTH[then.getMonth()]} ${then.getDate()}`;
    return `${day} ${clock(then)}`;
  }

  /** What an opened job says: [[name, words]], without the ones with nothing to say. */
  function jobFacts(j, now) {
    const how = JOB_BAD[j.status] ? jobState(j).replace(/^./, (c) => c.toLowerCase()) : j.status === "ok" ? "went well" : "";
    const ai = !j.ai ? "none" : j.cost ? `about ${money(j.cost.run)} a run, ${money(j.cost.month)} a month` : "uses AI, not measured";
    const next = j.status === "off" ? "" : j.next ? jobNext(j.next, now) : j.group === "review" ? "no day set" : "";
    const costs = reviewRuns(j) ? ["Costs", j.price || reviewRuns(j).costs] : ["AI", ai];
    return [["What for", j.what], ["Next", next], ["Runs", jobStarts(j) ? "" : jobWhen(j.when)], ["As of", j.asOf], ["Last run", [jobRan(j, now), how].filter(Boolean).join(", ")], ["Result", j.result], costs].filter(([, said]) => said);
  }

  /** The list. `server`: {at, list, failed} as Hermes said it last, or null where the settings name none. `macs`: [{machine, at, list}].
   *  The phone gets no `at` of what is fresh, and `read` instead. "All went well" is only said when each job that is on is known to have. */
  function jobs({ server, macs, asked }, now) {
    const several = (macs ?? []).length > 1; // the same jobs on each
    // what a sleeping Mac said is marked on each of its rows: a review of its own stands among Hermes's, under no "as of" heading
    const own = (macs ?? []).flatMap((m) => m.list.map((j) => onMac(j, asked?.[`${m.machine}:${j.id}`], now - (m.at ?? now) > MAC_AWAY))
      .map((j) => (several ? { ...j, id: `${m.machine}:${j.id}`, name: `${j.name} · ${m.machine}` } : j))
      .map((j) => (now - (m.at ?? now) > MAC_AWAY ? { ...j, asOf: jobLast(m.at, now) } : j)));
    // a "look" row is only the day of a dated look: it goes onto the job it names, and is no job of its own
    // it also says how a review that was pressed stands. A Mac that is away can't say it runs: the run may be over, or have died
    const looks = own.filter((j) => j.group === "look"), named = (j) => j.id.split(":").pop();
    const days = new Map(looks.filter((j) => j.next).map((j) => [named(j), j.next]));
    const desk = new Map(looks.filter((j) => j.desk && !(j.desk === "runs" && j.asOf)).map((j) => [named(j), j]));
    const said = Math.min(...(macs ?? []).map((m) => m.at ?? now), now), away = now - said > MAC_AWAY;
    const off = new Set(looks.filter((j) => j.off).map(named)); // turned off here: it doesn't start by itself
    const pressed = (j) => {
      if (!REVIEW_RUNS[j.id]) return j;
      const words = doing(desk.get(j.id), asked?.[j.id], now, away), busy = desk.has(j.id) || asked?.[j.id]?.state === "waiting";
      const not = off.has(j.id) ? "review-off" : "review-on", line = words || (off.has(j.id) && "Turned off: it doesn't start by itself.");
      return { ...j, press: busy ? [] : REVIEW_RUNS[j.id].buttons.map(([what]) => what).filter((what) => what !== not), ...(line ? { doing: line } : {}), ...(off.has(j.id) ? { next: undefined } : {}) };
    };
    const there = (server?.list ?? []).map((j) => pressed(days.has(j.id) ? { ...j, next: days.get(j.id) } : j));
    const all = [...(server?.failed ? there.map((j) => ({ ...j, press: [] })) : there), ...own.filter((j) => j.group !== "look")]; // nothing to press on what is from before
    const bad = all.filter((j) => JOB_BAD[j.status]), lost = !!server?.failed, reading = !!server && !lost && !server.at && !server.read;
    const notes = [];
    if (lost) notes.push(server.at && server.list.length ? `Hermes can't be reached. This is from ${jobLast(server.at, now)}.` : "Hermes can't be reached, so only the Mac's own are here.");
    const age = away ? ` · as of ${jobLast(said, now)}, the Mac is away` : "";
    const n = (rows, status) => rows.filter((j) => j.status === status).length;
    const rest = (rows) => [[n(rows, "off"), "off"], [n(rows, "new"), "not run yet"]].filter(([many]) => many).map(([many, what]) => `${many} ${what}`);
    const unsure = lost ? "Hermes away" : reading ? "reading…" : away ? "the Mac is away" : "";
    const part = (key, name, rows) => ({ key, name, rows, folded: JOB_FOLDED.includes(key), fold: `${count(rows.length)}, ${rest(rows).join(", ") || "all fine"}` });
    const well = (group) => all.filter((j) => j.group === group && !JOB_BAD[j.status] && j.status !== "off");
    const groups = JOB_GROUPS.map(([key, name]) => part(key, key === "mac" ? `${name}${age}` : name, key === "review" ? well(key).sort((a, b) => reviewPlace(a) - reviewPlace(b)) : well(key)));
    groups.splice(3, 0, part("paused", "Off", all.filter((j) => j.status === "off"))); // after what tells and what does
    const parts = [part("failed", "Failed", bad), ...groups];
    return {
      parts: parts.filter((p) => p.rows.length), notes, bad: bad.length > 0 || lost,
      line: bad.length ? `${bad.length} failed` : lost || reading ? unsure : all.length ? unsure || rest(all).length ? `${n(all, "ok")} fine, ${[...rest(all), ...(unsure ? [unsure] : [])].join(", ")}` : `${all.length}, all fine` : "none",
      head: [count(all.length), bad.length ? `${bad.length} failed` : unsure || (n(all, "new") ? `${n(all, "ok")} went well` : "all went well"), ...rest(all)].join(" · "),
    };
  }

  // --- the jobs in the line-up: those that run now among what is worked on, and what is next by the clock ---

  const JOB_STAYS = 600; // seconds one that was pressed stays after it ends
  const JOB_ENDED = { ok: "it ran, and went well", failed: "it failed", stopped: "it stopped before it was done", cancelled: "it was cancelled" };
  const JOB_BY = { you: ["a job, you pressed Run now", "you"], hand: ["a job, started by hand", "hand"], clock: ["a job", "the clock"] }; // `hand`: a session or a command did
  const JOB_LAST = { failed: "failed last time", undelivered: "couldn't deliver last time", behind: "behind schedule" };
  /** Does it run every hour or more often? `when`: a cron line, or Hermes's `every 30m`. */
  function often(when) {
    const every = /^(?:\*\/(\d+) |every (\d+)m$)/.exec(when ?? "");
    return every ? +(every[1] ?? every[2]) <= 60 : /^(\S+ \*(\/1)? |every 1h$)/.test(when ?? "");
  }
  /** Is what Hermes said of its jobs too old to count on: it can't be reached, or this screen hasn't read it for a while (asleep, no network)? */
  const oldJobs = (server, at) => !!server && (!!server.failed || at - (server.at ?? at) > MAC_AWAY);
  /** How long a job takes, in words; "" where no record says. */
  const takes = (s) => (s == null ? "" : s <= 60 ? "a minute or less" : s < 3000 ? `about ${Math.round(s / 60)} min` : duration(s / 60));
  const jobRows = (list) => list.parts.flatMap((p) => p.rows);

  /** The rows of Working now for jobs: one you or a session started, also for 10 minutes after it ends, and any other that runs longer than a
   *  minute. `facts` and `note`: what a press on the row unfolds.
   *  Nothing of what Hermes or a sleeping Mac said before they went away is taken to still run. */
  function jobThings(got, now) {
    if (!got) return [];
    const at = now / 1000;
    return jobRows(jobs({ ...got, server: oldJobs(got.server, at) ? null : got.server }, at)).flatMap((j) => {
      const ran = j.running && j.since ? Math.max(0, at - j.since) : 0, you = j.by === "you", pressed = you || j.by === "hand", by = JOB_BY[j.by];
      const going = !!j.running && (pressed || (j.since ? ran > 60 : !often(j.when))), over = !j.running && pressed && !!j.ended && at - j.ended <= JOB_STAYS;
      if (j.asOf || !(going || over)) return [];
      const long = going && j.usual != null && ran > Math.max(1.5 * j.usual, 60), ago = Math.floor((at - j.ended) / 60);
      const so = going && j.since && `${ran < 60 ? `${Math.floor(ran)} sec` : `${Math.floor(ran / 60)} min`} so far${j.usual == null ? "" : `, usually ${takes(j.usual)}`}`;
      const sub = over ? `${you ? "a job you pressed" : by[0]} · ${JOB_ENDED[j.how] ?? "it ended"}${j.how === "stopped" ? "" : `, ${ago ? `${ago} min ago` : "just now"}`}` : [by?.[0] ?? "a job", so].filter(Boolean).join(" · ");
      return [{ id: `job:${j.id}`, job: j.id, ...(over && { over }), what: "topic", title: `⟳ ${j.name}`, status: "works", step: "", due: null, deadline: null, at: null, minutes: 0, project: "", area: "", projectName: "",
        facts: [by && ["Started by", [by[1], going && j.since && clock(new Date(j.since * 1000))].filter(Boolean).join(", ")], j.next && ["Next by itself", jobNext(j.next, at)]].filter(Boolean),
        note: pressed ? "It stays here 10 minutes after it ends, with how it went." : "",
        run: { sub, side: long ? "longer than usual" : "", long }, time: going && j.since && j.usual != null ? { due: j.since + j.usual, after: 0 } : undefined }];
    });
  }

  /** The part "By the clock", or null where there is nothing to say. `checks`: [[a moment of a day, how many checks of the desk are due then]].
   *  -> {next, first, n, rows: [{job, time, name, usual, day}], checks, small, tail, age}: the jobs that run less often than every hour until
   *  tomorrow evening, the others in one line, how many aren't well, and how old it is where Hermes or the Mac is away. `day`: where
   *  tomorrow begins. One whose time has passed stands there as late, unless what we know is old: then it may have run. */
  function byClock(got, checks, now) {
    if (!got) return null;
    const at = now / 1000, list = jobs(got, at), all = jobRows(list).filter((j) => j.status !== "off");
    const today = new Date(now), midnight = (n) => new Date(today.getFullYear(), today.getMonth(), today.getDate() + n).getTime() / 1000;
    const old = oldJobs(got.server, at), mine = new Set((got.server?.list ?? []).map((j) => j.id)), late = (j) => j.next < at - 60;
    const due = all.filter((j) => !often(j.when) && j.next && j.next < midnight(2) && !(late(j) && (j.asOf || old && mine.has(j.id)))).sort((a, b) => a.next - b.next);
    const from = due.findIndex((j) => j.next >= midnight(1)), ahead = due.find((j) => !late(j)), time = (j) => clock(new Date(j.next * 1000));
    const rows = due.map((j, i) => ({ job: j.id, time: time(j), name: j.name, usual: [JOB_LAST[j.status] ?? (!late(j) ? "" : j.running ? "runs now" : "due now"), takes(j.usual)].filter(Boolean).join(" · "), ...(i && i === from && { day: "Tomorrow" }) }));
    const small = all.filter((j) => often(j.when)), bad = small.filter((j) => JOB_BAD[j.status]), fresh = small.filter((j) => j.status === "new").length, away = all.find((j) => j.asOf);
    const ill = bad.length + due.filter((j) => JOB_BAD[j.status]).length;
    const age = [...list.notes, old && !got.server.failed && `Hermes's jobs are as of ${jobLast(got.server.at, at)}.`, away && `The Mac's own are as of ${away.asOf}.`].filter(Boolean).join(" ");
    const n = small.length, said = !n ? "" : bad.length ? `${bad.length} of ${n} small jobs ${bad.length === 1 ? "isn't" : "aren't"} well: ${bad.map((j) => j.name).join(", ")}.`
      : `${n} small job${n === 1 ? " runs" : "s run"} every hour or more often${age ? "" : fresh ? `: ${fresh} not run yet` : ": all well"}.`;
    const checked = (checks ?? []).filter(([when]) => when >= midnight(0)).sort((a, b) => a[0] - b[0]).map(([when, many], i) => `${i ? many : `${many} thing${many === 1 ? "" : "s"}`} on ${WEEK[new Date(when * 1000).getDay()].slice(0, -1)}`);
    if (!rows.length && !said && !checked.length && !age) return null;
    return { next: ahead ? time(ahead) : "", first: ahead ? `${ahead.name}, ${time(ahead)}` : "", n: rows.length, rows, checks: checked.length ? `The desk checks: ${checked.join(", ")}` : "", small: said, tail: !ill ? "" : ill === 1 ? "one isn't well" : `${ill} aren't well`, age };
  }

  // --- a topic, plan or card named in a message is a link to it, the same on the Mac and the phone ---
  /** [[name in small letters, where it leads]] of what has a name; `topics`: [{title, name, private, to}], `cards`: [{title, short, private, to}].
   *  A private one is left out whole, so nothing says it is there. A topic goes before a card; of two topics, or two cards, with one name
   *  neither is a link: it could be the wrong one. */
  function linkNames(topics, cards) {
    const [first, second] = [topics, cards].map((list) => {
      const all = new Map();
      for (const x of list) {
        if (x.private) continue;
        for (const words of [x.title, x.name, x.short]) {
          const name = String(words ?? "").replace(/^plan:\s*/i, "").trim().toLowerCase();
          if (name.length > 2) all.set(name, all.has(name) && all.get(name) !== x.to ? null : x.to);
        }
      }
      return all;
    });
    return [...new Map([...second, ...first])].filter(([, to]) => to !== null);
  }
  const byWord = new WeakMap(), WORDS = /[^\s!"#$%&'()*+,.:;<=>?@[\\\]^`{|}~“”‘’«»…—–]+/g;
  /** `text` in pieces, [[words, where they lead or null]]. A name of one word is often an ordinary word ("Retro", "Locks"): it leads
   *  only when quoted or called a topic or a plan. `names`: what `linkNames` gave. */
  function namesIn(text, names) {
    const low = text.toLowerCase(), found = [], JOINED = /[\p{L}\p{N}_/-]/u;
    if (low.length !== text.length) return [[text, null]]; // a letter that grows when made small: the places wouldn't fit
    const shut = !low.includes("`") && !low.includes("://") ? [] : [...low.matchAll(/`[^`\n]+`|[a-z][a-z0-9+.-]*:\/\/\S+/g)].map((m) => [m.index, m.index + m[0].length]); // code and addresses
    // Hundreds of names and lines on a page, and Herdr breaks off a slow draw: at each word only names that begin with it are looked up, by their lengths
    if (!byWord.has(names)) {
      const starts = new Map();
      for (const [name] of names) {
        const first = name.match(WORDS)?.[0];
        if (first === undefined) continue;
        if (!starts.has(first)) starts.set(first, new Map());
        const skip = name.indexOf(first);
        starts.get(first).set(`${skip} ${name.length}`, [skip, name.length]);
      }
      byWord.set(names, { starts, all: new Map(names) });
    }
    const { starts, all } = byWord.get(names);
    let from = 0;
    for (const word of low.match(WORDS) ?? []) {
      const here = low.indexOf(word, from);
      from = here + word.length;
      for (const [skip, length] of starts.get(word)?.values() ?? []) {
        const at = here - skip, end = at + length, name = low.slice(Math.max(0, at), end), to = all.get(name);
        if (at < 0 || to === undefined) continue;
        const before = low.slice(Math.max(0, at - 7), at), after = low.slice(end, end + 7);
        if (JOINED.test(before.slice(-1)) || JOINED.test(after.slice(0, 1)) || /^\.[\p{L}\p{N}]/u.test(after) || shut.some(([a, b]) => at < b && end > a)) continue;
        if (!/\s/.test(name) && !(/["“'‘«]$/.test(before) && /^["”'’»]/.test(after)) && !/\b(topic|plan) $/.test(before) && !/^ (topic|plan)\b/.test(after)) continue;
        found.push([at, end, to]);
      }
    }
    const out = [];
    let done = 0;
    for (const [at, end, to] of found.sort((a, b) => a[0] - b[0] || b[1] - a[1])) {
      if (at < done) continue;
      if (at > done) out.push([text.slice(done, at), null]);
      out.push([text.slice(at, end), to]);
      done = end;
    }
    if (done < text.length || !out.length) out.push([text.slice(done), null]);
    return out;
  }

  // --- one card after another: the row, on the phone and on the Mac ---
  // {from: the list it was started in, ids: its cards in that order, done: id -> what was done, skipped: ids}. What a screen knows of a card it says in
  // `at`: {held(id): pressed, and not known to have come over; card(id); open(c): may it be in a row; off(c): is it put off; lost(id): its press wasn't saved}.
  const DID = { snooze: "put off", discuss: "asked about" };
  const row = {
    MS: 10000, // how long an answer waits for Undo: the person is at another card by then
    SKIP: "Skip", PREVIOUS: "Previous", NEXT: "Next", LEAVE: "Back to the list", GONE: "That one is gone from the list.", HELD: "That one is on its way.",
    /** It goes on from the card that was opened, and those above it come last. One card alone has none. */
    of(from, ids, id) {
      const i = ids.indexOf(id);
      return i < 0 || ids.length < 2 ? null : { from, ids: [...ids.slice(i), ...ids.slice(0, i)], done: {}, skipped: [] };
    },
    /** "done", "open", "skipped", or "gone": answered or changed elsewhere. Worked out from the list, so a press that failed is open again. */
    standing(r, id, at) {
      if (at.held(id)) return "done";
      const c = at.card(id), did = r.done[id];
      if (did && !at.lost(id) && !(did === "answered" && c) && !(did === "put off" && c && !at.off(c))) return "done";
      if (!c || !at.open(c)) return "gone";
      return r.skipped.includes(id) ? "skipped" : "open";
    },
    /** A new list: what was answered elsewhere leaves the row, what is new joins at the end. The open one stays. true: the row is another now. */
    catchUp(r, cur, scope, at) {
      const before = r.ids.join();
      r.ids = r.ids.filter((id) => id === cur || row.standing(r, id, at) !== "gone");
      for (const id of scope) if (!r.ids.includes(id) && row.standing(r, id, at) === "open") r.ids.push(id);
      return r.ids.join() !== before;
    },
    /** The next one nobody has dealt with, from here on and then from the top; "end" when there is none. */
    next(r, cur, at) {
      const i = r.ids.indexOf(cur), order = [...r.ids.slice(i + 1), ...r.ids.slice(0, Math.max(i, 0))];
      return order.find((id) => row.standing(r, id, at) === "open") ?? "end";
    },
    did(r, id, what) {
      r.done[id] = DID[what] ?? "answered";
      r.skipped = r.skipped.filter((x) => x !== id);
    },
    skip(r, cur) { r.skipped = [...r.skipped.filter((id) => id !== cur), cur]; },
    /** The last one that was skipped and is still there. */
    previous: (r, cur, at) => r.skipped.filter((id) => id !== cur && row.standing(r, id, at) === "skipped").at(-1),
    place(r, cur) { const n = r.ids.indexOf(cur) + 1; return n ? `${n} of ${r.ids.length}` : "The end"; },
    /** The end: how many of what, the cards that are left, and the button that goes through them. */
    ended(r, at) {
      const left = r.ids.filter((id) => ["open", "skipped"].includes(row.standing(r, id, at))), failed = left.filter((id) => at.lost(id)), fresh = left.filter((id) => !failed.includes(id) && !r.skipped.includes(id));
      const did = (what) => r.ids.filter((id) => r.done[id] === what && row.standing(r, id, at) === "done").length;
      const counts = [[did("answered"), "answered"], [did("put off"), "put off"], [did("asked about"), "asked about"], [left.length - failed.length - fresh.length, "skipped"], [fresh.length, "new"], [failed.length, "not saved"]];
      return { left, counts, head: counts.filter(([n]) => n).map(([n, w]) => `${n} ${w}`).join(", ") || "Nothing left here",
        again: left.length ? `Go through the ${left.length} ${fresh.length === left.length ? "new" : failed.length || fresh.length ? "left" : "skipped"}` : "" };
    },
    /** What can be taken back. `words`: what was answered or typed, or until when. */
    said: (what, words) => (what === "snooze" ? `You put it off: ${words}` : what === "discuss" ? `You wrote “${words}”` : `You answered “${words}”`),
    lost: (name, why) => `Not saved: ${name}. ${why}`,
  };

  // What a lookup found, on its card: `result`, `left` (lines left for the person) and `sites`. Web pages could have steered the first two, so both screens
  // show them in one block under `FOUND_HEAD`, as plain words with only a whole https address to press. A long result shows its beginning until it is opened.
  const FOUND_HEAD = "Made from web pages others wrote. Not checked.", LONG_RESULT = 700, RESULT_START = 420;
  function beginning(result) {
    let out = "";
    for (const line of result.split("\n")) {
      if (out.length + line.length > RESULT_START) { // cut only at a space: half an address would lead somewhere else
        if (!out) out = line.slice(0, RESULT_START + 1).replace(/\S*$/, "");
        break;
      }
      out += `${out ? "\n" : ""}${line}`;
    }
    return `${out.trimEnd()} …`;
  }
  /** What to draw of it, or null for a card without. `open`: a long one was opened. */
  function found(c, open) {
    const result = c.result ?? "", left = c.left ?? [], sites = c.sites ?? [];
    if (!result && !left.length && !sites.length) return null;
    const long = result.length > LONG_RESULT, minutes = Math.round(result.split(/\s+/).length / 200);
    return { result, left, sites, shown: long && !open ? beginning(result) : result, long,
      fold: !long ? null : open ? "Fold the result ▴" : `Read all of it · ${minutes < 1 ? "under a minute" : `about ${minutes} min`} ▾`,
      copy: !!result && (!long || !!open), all: !long || !!open, // `all`: copy and sites stand under a short or an opened one
      sitesHead: sites.length > 3 ? `Sites it opened · ${sites.length}` : null, sitesLine: `Sites it opened: ${sites.join(", ")}` };
  }

  globalThis.viewRules = { FOUND_HEAD, found, row, ASKS, TURNS, statusWord, listed, noCard, PAGE_ORDER, DONE_SHOWN, strip, linkNames, namesIn, jobs, jobWhen, jobLast, jobRan, jobFacts, jobState, jobSaid, jobBefore, jobButtons, jobSure, jobStarts, jobPick, jobDraft, jobSet, jobAddTime, jobDropTime, jobEditor, jobSend, JOB_SURE, ALL_SHOWN, quietAnswer, talks, unread, talkHeads, boxUnder, toRead, boxNew, sayWords, needsWords, didWords, numbers, offered, spoken, awaits, lineWords, askedAt, saidWord, lookedAt, newTopic, ACTIVE, PLAIN, STATUS, WHATS, AREAS, DUE, allowed, kinds, statuses, tidy, isDue, fits, inProject, arrange, timeWords, walkOf, moved, moving, waitsOf, waitGroups, backWords, stateTail, taskWords, DUE_SHOWN, isLate, lateWords, FINISHED, TASK_STATES, dayOf, doneOf, decidedOf, allOk, words, picks, stepOf, lastNews, nameOf, another, duration, sessionTimes, queueWords, queueHead, runThings, jobThings, byClock, wholeQueue, stepRows };
})();
