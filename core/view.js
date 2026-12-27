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
  const KINDS = { "": [...ASKS, "task"], asks: ASKS }; // topics, projects, messages and results are picked by name, so nothing stands twice in a view
  const kinds = (what) => KINDS[what] ?? [what];

  const WHATS = [["", "everything to do"], ["project", "projects"], ["topic", "topics"], ["asks", "questions, plans, to try"], ["plan", "plans"], ["question", "questions"],
    ["try", "things to try"], ["task", "tasks"], ["message", "messages"], ["result", "results"]];
  // in the order the left side of Projects has them (`core/one_view.py`)
  const STATUS = { needs: "Needs me", stopped: "Stopped", works: "In progress", planned: "Planned", blocked: "Waiting", idea: "No plan yet", tasks: "Only tasks", nothing: "Nothing open", done: "Done", signed: "Signed off" };
  const HAS = { plan: ["needs"], question: ["needs"], try: ["needs"], task: ["needs", "works", "blocked", "planned", "idea", "done"],
    topic: ["needs", "stopped", "works", "blocked", "planned", "idea", "done", "signed"], project: Object.keys(STATUS).filter((s) => s !== "signed") };
  const STEPS = { plan: "Plan", build: "Build", review: "Review", release: "Release", check: "Check" };
  const PLACES = { home: "at home", errands: "on errands", phone: "by phone", computer: "at the computer", driving: "in the car", online: "online" };
  const AREAS = ["work", "home", "personal", "family", "financial"];
  const DUE = { today: "today or late", week: "this week or late" };
  const MINUTES = [0, 2, 5, 10, 15, 30, 60];
  const NOT_DUE = ["done", "blocked", "idea"]; // a task that is done, waits or is in the backlog
  const GROUPS = { project: "by project", status: "by state", date: "by due date", none: "no groups" };
  const ORDERS = { "": "the usual", new: "newest first", old: "oldest first", due: "by due date" };
  const DATES = ["Late", "Today", "Next 7 days", "Later", "No date"];
  const cap = (s) => s && s[0].toUpperCase() + s.slice(1);

  const statuses = (what) => { const has = kinds(what).flatMap((k) => HAS[k] ?? []); return Object.keys(STATUS).filter((s) => has.includes(s)); };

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
      group: what === "project" ? ["status", "none"] : ["project", ...(statuses(what).length > 1 ? ["status"] : []), ...(dated ? ["date"] : []), "none"],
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
  function arrange(view, things, today) {
    const states = Object.keys(STATUS), key = new Map();
    const time = (t) => Date.parse(t.at) || 0;
    for (const t of things) {
      const usual = t.what === "topic" || t.what === "project" ? states.indexOf(t.status) : t.what === "message" || t.what === "result" ? -time(t)
        : t.what === "task" ? (isDue(t, today) ? 3 : t.status === "idea" ? 5 : 4) : ASKS.indexOf(t.what);
      const by = view.order === "new" ? -time(t) : view.order === "old" ? time(t) || Infinity : view.order === "due" ? firstDate(t) || "9999" : 0;
      key.set(t, [by, usual, OVER.includes(t.status) ? -time(t) : 0]);
    }
    const cmp = (a, b) => (a < b ? -1 : a > b ? 1 : 0); // dates and numbers alike: localeCompare is slow in Herdr
    const sorted = [...things].sort((a, b) => { const x = key.get(a), y = key.get(b); return cmp(x[0], y[0]) || cmp(x[1], y[1]) || cmp(x[2], y[2]); });
    const name = { project: (t) => t.projectName || t.project || cap(t.area) || "No project", status: (t) => STATUS[t.status] ?? "", date: (t) => dateGroup(t, today), none: () => "" }[view.group];
    const groups = new Map();
    for (const t of sorted) { const n = name(t); if (!groups.has(n)) groups.set(n, []); groups.get(n).push(t); }
    const out = [...groups].map(([n, list]) => ({ name: n, things: list }));
    const fixed = { status: Object.values(STATUS), date: DATES }[view.group];
    return fixed ? out.sort((a, b) => fixed.indexOf(a.name) - fixed.indexOf(b.name)) : out;
  }

  /** The topics that wait, in three groups: {date, after, open}. One that waits for another topic and for a date is there for the topic: it is
   *  over at the first of the two. `waiting`: as `glance` in core/topics.py gives it. */
  function waitsOf(topics) {
    const all = topics.filter((t) => t.state === "blocked"), of = (t) => t.waiting ?? {};
    return { date: all.filter((t) => !of(t).on && of(t).until).sort((a, b) => (of(a).until < of(b).until ? -1 : of(a).until > of(b).until ? 1 : 0)),
      after: all.filter((t) => of(t).on), open: all.filter((t) => !of(t).on && !of(t).until) };
  }
  const WAITS = [["date", "Back on a date"], ["after", "After another topic"], ["open", "Without a date"]];
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const dayOf = (date) => `${MONTHS[date.slice(5, 7) - 1]} ${+date.slice(8, 10)}`; // toLocaleDateString for each line is more than Herdr lets a draw take
  const firstBack = (topics) => topics.filter((t) => t.state === "blocked").map((t) => t.waiting?.until).filter(Boolean).sort()[0];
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
  const awaits = (thread) => { const last = thread[thread.length - 1]; return !last || !byUser(last) ? "" : "none" in last ? ["No answer came.", last.none].filter(Boolean).join(" ") : "Being answered. The reply comes here."; };
  /** On the line of what has a reply the user hasn't answered: first that, then what it says anyway. `result`: of one they said wasn't right. */
  const lineWords = (words, { replied, result } = {}) => [replied && "replied", result && "you said: not right", words].filter(Boolean).join(" · ");
  /** Where a line of Messages or the search opens, if not on a page of its own: where it was written. {card, topic, project}, each null if it isn't that. */
  const askedAt = (m) => (m.asked ? { card: m.asked.card, topic: m.asked.topic, project: m.asked.card || m.asked.topic ? null : m.project ?? "" } : null);
  /** What became of a message, in a list's words, on every screen. The code that has the record says which it is (`stands` in core/answers.py); "" for one it says nothing of. */
  const SAID = { saved: "not picked up yet", held: "held", sent: "handed over", arrived: "no answer yet", answered: "answered", dealt: "dealt with", way: "on its way", none: "no answer came", ended: "ended, no answer", closed: "task closed", refused: "not used" };
  const saidWord = (m) => SAID[m.state] ?? "";
  /** At the foot of a card: what the session looked at before it asked. */
  const lookedAt = (c) => (c.looked ? `Looked at first: ${c.looked}` : "");
  const newTopic = (title) => `Your new topic: ${title} ›`;

  const OVER = ["done", "signed"];
  const UNSAID = "Not said yet whether it is live"; // of one that is done, until the front desk wrote what came out
  /** A topic as a thing of its own once it is done: signed off or not, since when, and what came out. `t`: as `glance` in core/topics.py gives it. */
  function doneOf(t) {
    if (t.state !== "done" || !("signed" in t)) return { status: t.state }; // without it: private on the phone, or from a Mac that is older than this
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
    message: "Messages", result: "What came out in the last week" };
  const THAT = { needs: "that need you", stopped: "that stopped", works: "in progress", blocked: "that wait", planned: "that are planned", idea: "with no plan yet", tasks: "with only tasks", nothing: "with nothing open", done: "that are done", signed: "that you signed off" };
  /** The view as a sentence. `names`: {label: a project's name}. */
  function words(view, names = {}) {
    const one = statuses(view.what).length < 2, approve = view.what === "plan" || view.status === "needs" && view.step === "plan";
    const w = [NOUN[view.what]];
    if (approve) w.push("waiting for your approval");
    else {
      if (view.status && !one) w.push(view.what ? THAT[view.status] : THAT[view.status].replace(/need|wait/, "$&s").replace(" are ", " is "));
      if (view.step) w.push(`at ${STEPS[view.step]}`);
    }
    if (view.project) w.push(view.project !== ACTIVE ? (view.what === "project" ? `called ${names[view.project] ?? view.project}` : `in ${names[view.project] ?? view.project}`) : view.what === "project" ? "with an active note" : "in active projects");
    if (view.area) w.push(`in ${cap(view.area)}`);
    if (view.due) w.push(`due ${DUE[view.due]}`);
    if (view.place) w.push(PLACES[view.place]);
    if (view.minutes) w.push(`of ${view.minutes} minutes or less`);
    const how = [view.show && "with the last result", view.order && ORDERS[view.order], view.group !== "none" && `grouped ${GROUPS[view.group]}`].filter(Boolean);
    return [w.join(" "), ...how].join(", ");
  }

  /** The picks that mean something for this view: [{key, name, now, options: [{label, set, on}]}]. `set` is what a press changes; pass
   *  `tidy({...view, ...set})`. A row with one answer isn't there. `projects`: [{project, name}], those that can be named. `steps`: the step is a
   *  row of its own, for a screen that shapes views; else it is one of the states, "Waiting for approval". */
  function picks(view, projects = [], { steps = false } = {}) {
    const may = allowed(view.what, view), out = [];
    const row = (key, name, options) => {
      if (options.length < 2) return;
      const list = options.map(([label, set]) => ({ label, set, on: Object.entries(set).every(([k, v]) => view[k] === v) }));
      out.push({ key, name, options: list, now: list.find((o) => o.on)?.label ?? "" });
    };
    const each = (key, names) => may[key].map((v) => [names(v), { [key]: v }]);
    row("what", "What", WHATS.map(([k, label]) => [label, { what: k }]));
    const known = projects.some((p) => p.project === view.project) || !view.project || view.project === ACTIVE ? projects : [...projects, { project: view.project, name: view.project }];
    row("project", "Project", [["all", { project: "", area: "" }], ["active ones", { project: ACTIVE, area: "" }], ...AREAS.map((a) => [`${cap(a)} (area)`, { project: "", area: a }]), ...known.map((p) => [p.name, { project: p.project, area: "" }])]);
    // a plan has one state and a question too: nothing to pick
    const alone = steps ? {} : { step: "" };
    if (statuses(view.what).length > 1) row("status", "State", [["any", { status: "", ...alone }], ...(!steps && may.step.includes("plan") ? [["Waiting for approval", { status: "needs", step: "plan" }]] : []),
      ...statuses(view.what).map((s) => [STATUS[s], { status: s, ...alone }])]);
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

  globalThis.viewRules = { numbers, offered, spoken, awaits, lineWords, askedAt, saidWord, lookedAt, newTopic, ACTIVE, PLAIN, STATUS, WHATS, AREAS, DUE, allowed, kinds, statuses, tidy, isDue, fits, arrange, waitsOf, waitGroups, backWords, stateTail, taskWords, DUE_SHOWN, isLate, lateWords, FINISHED, TASK_STATES, dayOf, doneOf, decidedOf, allOk, words, picks, stepOf, nameOf, another };
})();
