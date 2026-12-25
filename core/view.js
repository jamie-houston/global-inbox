// A view: what is in it, by which fields, in which order, and its words. One file of rules for every screen, as plan.js is for
// plans: the Mac's panels have it as lib-view.js (a link, a real file once installed), a page loads it as a plain script. What may be saved is
// core/views.py, which has the same words (tests/test_views.mjs).
// So it imports and exports nothing, and leaves what it offers in `viewRules`.
// Each screen turns what it has into things: {id, what, title, project, projectName, active, area, status, step, due, deadline, asleep, place,
// minutes, at, last}. `project` is a label ("" for none), `active` whether that project's note is active, `at` a time, `due` a date.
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
  const STATUS = { needs: "Needs me", stopped: "Stopped", works: "In progress", blocked: "Blocked", planned: "Planned", idea: "No plan yet", tasks: "Only tasks", nothing: "Nothing open", done: "Done" };
  const HAS = { plan: ["needs"], question: ["needs"], try: ["needs"], task: ["needs", "works", "blocked", "planned", "idea", "done"],
    topic: ["needs", "stopped", "works", "blocked", "planned", "idea", "done"], project: Object.keys(STATUS) };
  const STEPS = { plan: "Plan", build: "Build", review: "Review", release: "Release", check: "Check" };
  const PLACES = { home: "at home", errands: "on errands", phone: "by phone", computer: "at the computer", driving: "in the car", online: "online" };
  const AREAS = ["work", "home", "personal", "family", "financial"];
  const DUE = { today: "today or late", week: "this week or late" };
  const MINUTES = [0, 10, 15, 30, 60];
  const NOT_DUE = ["done", "blocked", "idea"]; // a task that is done, waits or is in the backlog
  const GROUPS = { project: "by project", status: "by state", date: "by due date", none: "no groups" };
  const ORDERS = { "": "the usual", new: "newest first", old: "oldest first", due: "by due date" };
  const DATES = ["Late", "Today", "Next 7 days", "Later", "No date"];
  const cap = (s) => s && s[0].toUpperCase() + s.slice(1);

  const statuses = (what) => { const has = kinds(what).flatMap((k) => HAS[k] ?? []); return Object.keys(STATUS).filter((s) => has.includes(s)); };

  /** The step a topic is at: its first open one, any chunk being "build". A topic that is done or has no steps is at none. */
  function stepOf({ steps, state }) {
    const next = steps.find((s) => !s.done);
    return !next || state === "done" ? "" : Object.keys(STEPS).find((k) => k !== "build" && STEPS[k] === next.name) ?? "build";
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
      minutes: some(tasks, MINUTES.includes(minutes) || !(Number.isInteger(minutes) && minutes > 0) ? MINUTES : [...MINUTES, minutes].sort((a, b) => a - b), 0),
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
   *  the other tasks as they were handed in, the backlog; topics and projects by where they stand; messages and results newest first. What has no time or date comes last. */
  function arrange(view, things, today) {
    const states = Object.keys(STATUS), key = new Map();
    const time = (t) => Date.parse(t.at) || 0;
    for (const t of things) {
      const usual = t.what === "topic" || t.what === "project" ? states.indexOf(t.status) : t.what === "message" || t.what === "result" ? -time(t)
        : t.what === "task" ? (isDue(t, today) ? 3 : t.status === "idea" ? 5 : 4) : ASKS.indexOf(t.what);
      const by = view.order === "new" ? -time(t) : view.order === "old" ? time(t) || Infinity : view.order === "due" ? firstDate(t) || "9999" : 0;
      key.set(t, [by, usual]);
    }
    const cmp = (a, b) => (a < b ? -1 : a > b ? 1 : 0); // dates and numbers alike: localeCompare is slow in Herdr
    const sorted = [...things].sort((a, b) => { const x = key.get(a), y = key.get(b); return cmp(x[0], y[0]) || cmp(x[1], y[1]); });
    const name = { project: (t) => t.projectName || t.project || cap(t.area) || "No project", status: (t) => STATUS[t.status] ?? "", date: (t) => dateGroup(t, today), none: () => "" }[view.group];
    const groups = new Map();
    for (const t of sorted) { const n = name(t); if (!groups.has(n)) groups.set(n, []); groups.get(n).push(t); }
    const out = [...groups].map(([n, list]) => ({ name: n, things: list }));
    const fixed = { status: Object.values(STATUS), date: DATES }[view.group];
    return fixed ? out.sort((a, b) => fixed.indexOf(a.name) - fixed.indexOf(b.name)) : out;
  }

  const NOUN = { "": "Everything to do", project: "Projects", topic: "Topics", asks: "Questions, plans and things to try", plan: "Plans", question: "Questions", try: "Things to try", task: "Tasks",
    message: "Messages", result: "What came out in the last week" };
  const THAT = { needs: "that need you", stopped: "that stopped", works: "in progress", blocked: "that are blocked", planned: "that are planned", idea: "with no plan yet", tasks: "with only tasks", nothing: "with nothing open", done: "that are done" };
  /** The view as a sentence. `names`: {label: a project's name}. */
  function words(view, names = {}) {
    const one = statuses(view.what).length < 2, approve = view.what === "plan" || view.status === "needs" && view.step === "plan";
    const w = [NOUN[view.what]];
    if (approve) w.push("waiting for your approval");
    else {
      if (view.status && !one) w.push(view.what ? THAT[view.status] : THAT[view.status].replace("need", "needs").replace(" are ", " is "));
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

  globalThis.viewRules = { ACTIVE, PLAIN, STATUS, WHATS, AREAS, DUE, allowed, kinds, statuses, tidy, isDue, fits, arrange, words, picks, stepOf, nameOf, another };
})();
