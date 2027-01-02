// The views of the phone's page: the buttons on All projects, Filter, the views on the Settings page, and what a pressed one shows. The list of them is the server's own
// (`gi view` there; POST /view changes it); what fits one, its order and its words are view.js's, loaded before this. Here: what the page has, turned
// into view.js's things, and the drawing. A view only shows. Loaded before page.js, whose helpers it uses once that is there.
const LOCAL = globalThis.giLocal ?? null, ON_MAC = LOCAL ? "in Overview" : "on the Mac"; // LOCAL: the page for this Mac's own browsers, where only a card's buttons send (page.local.js)
const phoneViews = (() => {
  "use strict";
  const rules = globalThis.viewRules;
  const KEPT = "gi-view", MORE = "view", NOTHING = "Nothing came out yet", UNSURE = "Only the Mac can say.";
  const MARK = { plan: "≡", question: "?", try: "▷", topic: "◆", project: "▣", message: "✉", result: "✓" }, KIND = { plan: "Plan", question: "Question", try: "To try" };
  const deskReads = (t) => t.wait === "took" && t.turn === "desk"; // a change to a plan that the front desk is to read: no more in the number, as on the Mac, until it is the person's turn
  const STATE = { doing: "works", waiting: "blocked", backlog: "idea", todo: "planned" };
  let on = "", draft = null; // the pressed view's name, and what is picked and kept by nobody: both outlast a reload
  let what = "", said = null; // what is open: "filter", "name" or "edit"; and what the last change did, with the way back
  let showAll = false; // the Filter's choices: also those with nothing in them, until the next pick
  try {
    const was = JSON.parse(localStorage.getItem(KEPT)) ?? {};
    [on, draft] = [String(was.on ?? ""), was.draft ? rules.tidy(was.draft) : null];
  } catch {} // nothing kept, or nothing that reads: everything shows

  // --- what the page has, as view.js's things -----------------------------------

  /** The tasks may have been read yesterday: the later of that day and the phone's own, so nothing that became due since is left out. */
  const dayOf = (d) => [d.tasks?.today, new Date().toLocaleDateString("en-CA")].filter(Boolean).sort().at(-1);
  const isAsleep = (t, now) => (t.asleep ?? 0) > now;
  const dates = (t) => ({ due: t.due ?? null, deadline: t.deadline ?? null });

  /** What became due since the tasks were read is in the number and on its line too. */
  function fresh(d) {
    const today = dayOf(d);
    if (!d.tasks?.today || d.tasks.today >= today) return d;
    const asked = new Set(d.cards.map((c) => c.about).filter(Boolean));
    for (const t of d.tasks.list) {
      if (t.due_now || !rules.isDue({ ...dates(t), status: "planned" }, today)) continue;
      t.due_now = true;
      if (t.needs || isAsleep(t, Date.now()) || !["todo", "doing"].includes(t.state) || asked.has(t.id)) continue;
      t.needs = true;
      d.lines.find((l) => (l.project ?? `area:${l.area}`) === (t.under ?? `area:${t.area}`))?.ids.push(`t:${t.id}`);
    }
    return d;
  }

  /** Each thing once. `raw`: the page's own row of it; `type`: the page it opens. Of a private one only that it is there: no kind, project or area. A card
   *  that is put off or waits for a reply is in no view, only in its folded line. */
  function thingsOf(d, now = Date.now()) {
    const names = new Map((d.lines ?? []).filter((l) => l.project).map((l) => [l.project, l.name]));
    const place = (label, area) => ({ project: label ?? "", projectName: names.get(label) ?? label ?? "", active: !!d.notes?.[label]?.active, area: d.notes?.[label]?.area || String(area ?? "").toLowerCase() });
    const HIDDEN = { project: "", projectName: "Private", active: false, area: "", private: true };
    const thing = (id, kind, raw, type, where, more) => ({ id, what: kind, raw, type, status: "", step: "", due: null, deadline: null, asleep: false, place: "", minutes: 0, at: null, last: "", line: "", ...where, ...more });
    const topics = [], waits = [], lastOf = new Map(), newest = new Map();
    for (const p of d.projects ?? []) for (const t of p.topics) {
      const where = t.private ? HIDDEN : place(p.project), last = (t.page?.came ?? []).filter((x) => x.kind === "report" || x.kind === "reply").at(-1);
      const it = thing(`topic:${t.id}`, "topic", t, "topic", where, { time: t.time, after: t.after, begins: t.begins, since: t.since, rank: t.place, step: rules.stepOf(t), at: last?.at ?? null, came: last?.at ?? null, last: last?.text ?? "", ...rules.doneOf(t), owner: p });
      topics.push(it);
      for (const c of t.cards) lastOf.set(c, it.last);
      if (it.came && !(Date.parse(newest.get(p.project)?.came) >= Date.parse(it.came))) newest.set(p.project, it);
      // a plan, or a change to one, that waits without a card: its words are on the Mac
      if (t.wait && !deskReads(t)) waits.push(thing(`wait:${t.id}`, t.wait === "took" ? "question" : "plan", t, "topic", where, { status: "needs", step: t.wait === "took" ? "" : "plan", last: it.last, line: `Read this one ${ON_MAC}` }));
    }
    const list = d.tasks?.list ?? [], byId = new Map(list.map((t) => [t.id, t])), asked = new Set();
    const cards = d.cards.filter((c) => !c.waiting && !(typeof isHeld === "function" && isHeld(c.id)) && !(c.rec && c.until * 1000 > now)).map((c) => {
      const kind = c.private ? "question" : c.kind === "plan" ? "plan" : c.rec && c.kind === "todo" ? "try" : "question", about = byId.get(c.about);
      if (about && !about.step) asked.add(about.id); // the question stands for its task, with its dates; a subtask is there itself, as in the number
      return thing(`card:${c.id}`, kind, c, "card", c.private ? HIDDEN : place(c.project), { status: "needs", step: kind === "plan" ? "plan" : "", at: c.at ?? null, last: lastOf.get(c.id) ?? "", minutes: (c.size?.secs ?? 0) / 60, ...(about && !about.step && dates(about)) });
    });
    const tasks = list.filter((t) => !asked.has(t.id)).map((t) => {
      const asleep = isAsleep(t, now), yours = !asleep && (t.state === "todo" || t.state === "doing") && (t.step || t.request);
      return thing(`task:${t.id}`, "task", t, "task", place(t.under, t.area), { status: yours ? "needs" : STATE[t.state] ?? "planned", ...dates(t), asleep, place: t.context ?? "", minutes: t.minutes ?? 0 });
    });
    const projects = (d.lines ?? []).filter((l) => l.project).map((l) => {
      const mine = newest.get(l.project);
      return thing(`project:${l.project}`, "project", l, "project", l.project === "Private" ? HIDDEN : place(l.project), { status: stateOf(l), at: mine?.came ?? null, last: mine ? `${mine.raw.title}: ${mine.last}` : "", line: [l.first, l.side].filter(Boolean).join(" · ") });
    });
    const rows = (all, kind, type) => (all ?? []).map((m) => thing(`${kind}:${m.id}`, kind, m, type, m.private ? HIDDEN : place(m.project), { at: m.at }));
    return [...cards, ...waits, ...topics, ...projects, ...tasks, ...rows(d.msgs, "message", "msgs"), ...rows(d.fin, "result", "fin")];
  }

  /** What a view shows: {today, all, found, missed, unplaced, untold}. `missed`: due, and left out only by place or time. `unplaced`: how many other tasks
   *  are left out because they have none. `untold`: how many private ones may belong in it. */
  function worked(v, d, now = Date.now()) {
    const today = dayOf(d), all = thingsOf(d, now), found = all.filter((x) => rules.fits(v, x, today)), has = new Set(found);
    const wide = v.place || v.minutes ? { ...v, place: "", minutes: 0 } : null;
    const missed = wide ? all.filter((x) => !has.has(x) && rules.isDue(x, today) && rules.fits(wide, x, today)) : [];
    const unplaced = wide ? all.filter((x) => x.what === "task" && (v.place && !x.place || v.minutes && !x.minutes) && !missed.includes(x) && rules.fits(wide, x, today)).length : 0;
    const kinds = rules.kinds(v.what), asks = kinds.some((k) => KIND[k]);
    const untold = v.due || v.place || v.minutes ? 0 : all.filter((x) => x.private && !has.has(x) && (kinds.includes(x.what) || asks && x.type === "card") && (!v.status || v.status === x.status)).length;
    return { today, all, found, missed, unplaced, untold };
  }

  /** Waits for the person or is due, and isn't among what is shown. */
  const outside = (got) => { const shown = new Set([...got.found, ...got.missed]); return got.all.filter((x) => !shown.has(x) && (x.type === "card" || x.id.startsWith("wait:") || x.what === "task" && x.raw.needs)); };

  // --- what is shown ------------------------------------------------------------

  const views = () => (data.views ?? []).filter((v) => v.what !== "work"); // the Mac's own browser page reads the Mac's list
  const pressed = () => views().find((v) => v.name === on) ?? null;
  const same = (a, b) => JSON.stringify(rules.tidy(a)) === JSON.stringify(rules.tidy(b));
  /** The picks that aren't kept, else the pressed view; null: everything. */
  function shape() {
    if (draft && same(draft, pressed() ?? rules.PLAIN)) draft = null;
    return draft ?? (pressed() && rules.tidy(pressed()));
  }
  const now = () => shape() ?? rules.PLAIN;

  function keep() {
    try { localStorage.setItem(KEPT, JSON.stringify({ on, draft })); } catch {} // full or forbidden: then a reload shows everything
  }
  /** With two sides a kept view shows before any level is open. Once something is pressed there, All projects is open: else a card would take its place. */
  const redraw = () => (proj === null ? level(ALL, null, null, true) : draw());
  function show(name, picks = null) {
    [on, draft, showAll, moving] = [name, picks && rules.tidy(picks), false, null];
    most.clear();
    open.delete("outside");
    keep();
    redraw();
  }
  const clear = () => { [on, draft, what, there, moving] = ["", null, "", null, null]; keep(); };

  let there = null; // {project, name}: the view pressed on a project's own page, kept by nobody; All projects' own stays as it was
  /** A project's page: the row of the views that can show one project, and what the pressed one shows of it, or null. `here`: {project, area, active}. */
  function onProject(here) {
    const mine = views().map((x) => [x.name, rules.inProject(x, here)]).filter(([, v]) => v);
    if (!mine.length) return { row: [], body: null };
    const picked = there?.project === here.project ? mine.find(([name]) => name === there.name) : null;
    const row = fixed("views", [mine.map(([name]) => name), picked?.[0]], () => div("views", ...mine.map(([name]) => {
      const lit = picked?.[0] === name, b = button(name, () => { there = lit ? null : { project: here.project, name }; most.clear(); draw(); }, lit ? "on" : "");
      b.setAttribute("aria-pressed", lit);
      return b;
    })));
    return { row: [row], body: picked && view(picked[1], worked(picked[1], data), true) };
  }

  // the private line is no project to pick: what is in it would be told by what is not
  const named = (d = data) => (d.lines ?? []).filter((l) => l.project && l.project !== "Private").map((l) => ({ project: l.project, name: l.name }));
  const picksOf = (v, d = data) => rules.picks(v, named(d), { steps: true }).map((r) => (r.key === "what" ? { ...r, options: r.options.filter((o) => o.set.what !== "work") } : r)); // the Mac's own

  /** The Filter's rows as they are offered: {key, name, some, more}, by the same rules as on the Mac. A number is what picking it shows. None is said
   *  where the tasks it goes by weren't read, nor of everything with no view pressed: that list has none. */
  function choices(v, d, all, isPressed = false) {
    const things = thingsOf(d), today = dayOf(d);
    const count = (w) => (!d.tasks?.at && needsTasks(w) || !isPressed && same(w, rules.PLAIN) ? null : things.filter((x) => rules.fits(w, x, today)).length);
    return picksOf(v, d).map((r) => ({ key: r.key, name: r.name, ...rules.offered(r, rules.numbers(r, v, count), all) }));
  }

  function suggest(v) {
    const some = picksOf(v).filter((r) => !r.options[0].on && !["show", "group", "order"].includes(r.key)).map((r) => (r.key === "due" ? `due ${r.now}` : r.key === "status" || r.key === "step" ? r.now.toLowerCase() : r.now));
    const words = some.join(", ") || picksOf(v)[0].now;
    return another((words[0].toUpperCase() + words.slice(1)).slice(0, 40).trim());
  }
  const another = (name) => rules.another(name, views().map((v) => v.name));

  // --- changing the list: each step a body for /view, what it means here, and the same to take it back -----

  const fields = (was, v) => Object.keys(rules.PLAIN).filter((k) => was[k] !== v[k]).map((k) => `${k}=${v[k] || ""}`);
  const making = (name, v, at = null) => ({ name, new: true, place: at === null ? null : at + 1, fields: [`what=${v.what}`, ...fields({ ...rules.PLAIN, what: v.what }, v)] });
  const changing = (name, was, v) => ({ name, fields: fields(was, v) });

  /** One after the other; the first that is refused ends it, and what was done before it can be undone. `undoing`: what is being taken back. */
  async function run(steps, words, undoing = null) {
    if (busy) return;
    busy = true;
    say("Sending…");
    const did = [];
    let why = null;
    for (const s of steps) {
      sends++; // a list that was asked for before this is from before it
      try {
        const r = await fetch("/view", { method: "POST", headers: { "Content-Type": "application/json", "X-Gi-Page": "answer" }, body: JSON.stringify({ fields: [], ...s.body }), signal: AbortSignal.timeout(LIMIT) });
        const reply = await r.json();
        if (reply.views) data.views = reply.views;
        if (!reply.ok) why = reply.text;
      } catch {
        why = "No reply, so it may not be saved. Look at the buttons.";
      }
      if (why) break;
      did.push(s);
      s.after?.();
    }
    said = words && did.length ? { words: why ? "Only a part of it is changed." : words, back: did.reverse().map((s) => ({ body: s.undo, after: s.undone })) }
      : undoing && why ? { ...undoing, back: steps.slice(did.length) } : null;
    busy = false;
    say(why ?? "", !!why);
    keep();
    draw();
    await load();
    return !why;
  }

  function save() {
    const v = now(), from = on, name = another(rules.nameOf(drafts["view:name"] ?? "") || suggest(v));
    run([{ body: making(name, v), undo: { name, remove: true }, after: () => { [on, draft, what] = [name, null, ""]; delete drafts["view:name"]; },
      undone: () => { if (on === name && !draft) [on, draft] = [from, v]; } }], `“${name}” is a view on this phone now.`);
  }

  function change() {
    const was = pressed(), v = now();
    run([{ body: changing(was.name, rules.tidy(was), v), undo: changing(was.name, v, rules.tidy(was)), after: () => { [draft, what] = [null, ""]; } }], `“${was.name}” is changed.`);
  }

  const typedKey = (name) => `view:n:${name}`;
  /** Every name that was typed over, at Done on the Settings page. True once all of them are saved. */
  function rename() {
    const to = (from, name) => () => { if (on === from) on = name; delete drafts[typedKey(from)]; };
    const steps = views().map((v) => [v.name, rules.nameOf(drafts[typedKey(v.name)] ?? "")]).filter(([from, name]) => name && name !== from)
      .map(([from, name]) => ({ body: { name: from, rename: name }, after: to(from, name), undo: { name, rename: from }, undone: to(name, from) }));
    if (!steps.length) return true;
    return run(steps, steps.length === 1 ? "The view has its new name." : `${steps.length} views have their new names.`);
  }

  const move = (v, at, by) => run([{ body: { name: v.name, place: at + by + 1 }, undo: { name: v.name, place: at + 1 } }], `“${v.name}” is moved.`);
  function remove(v, at) {
    const was = on === v.name;
    run([{ body: { name: v.name, remove: true }, undo: making(v.name, rules.tidy(v), at), after: () => { if (was) on = ""; delete drafts[typedKey(v.name)]; }, undone: () => { if (was && !on && !draft) on = v.name; } }],
      `View “${v.name}” is deleted. What was in it is still there.`);
  }

  // --- drawing --------------------------------------------------------------------

  const div = (className, ...inside) => put(el("div", undefined, className), ...inside);
  const filter = () => { [what, showAll] = [what === "filter" ? "" : "filter", false]; redraw(); };

  function field(key, value, label, enter) {
    const input = el("input");
    input.value = drafts[key] ?? value;
    input.maxLength = 120;
    input.dataset.k = key;
    input.setAttribute("aria-label", label);
    input.oninput = () => { drafts[key] = input.value; };
    input.onkeydown = (e) => { if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); enter(); } };
    return input;
  }

  /** The buttons, on as many lines as it takes, and under them what is shown and the way to change it. */
  function head(n) {
    const v = now(), words = `${rules.words(v, Object.fromEntries(named().map((p) => [p.project, p.name])))}${shape() ? ` · ${n}` : ""}`;
    const out = [], names = views().map((x) => x.name);
    if (names.length) {
      out.push(fixed("views", [names, on], () => div("views", ...names.map((name) => {
        const b = button(name, () => { what = ""; said = null; show(on === name && !draft ? "" : name); }, on === name ? "on" : "");
        b.setAttribute("aria-pressed", on === name);
        return b;
      }))));
    }
    if (data.views_failed) out.push(fixed("views-failed", data.views_failed, () => el("p", `Can't read your views, so everything shows. ${data.views_failed}`, "st no note")));
    out.push(fixed("says", [words, what], () => div("says", el("span", words), link(what === "filter" ? "Close filter" : "Filter", filter))));
    if (what === "filter") out.push(drops(v));
    if (draft) out.push(saver(v));
    if (said) out.push(fixed("view-said", said.words, undone));
    return out;
  }

  function drops(v) {
    const rows = choices(v, data, showAll, !!pressed()), more = rows.some((r) => r.more);
    return fixed("drops", [rows, more], () => div("drops", ...rows.map((r) => {
      const s = el("select");
      r.some.forEach((o) => s.append(new Option(o.label, o.i)));
      s.value = r.some.find((o) => o.on)?.i ?? "";
      s.dataset.pick = r.key;
      s.onchange = () => show(on, { ...v, ...r.some.find((o) => o.i === +s.value).set });
      return put(el("label"), el("b", r.name), s);
    }), more ? link("Show all", () => { showAll = true; redraw(); }) : null));
  }

  /** Something is picked that isn't kept: change the pressed view, make a new one, or put it back. */
  function saver(v) {
    const was = pressed(), twin = views().find((x) => same(x, v)), back = () => { what = what === "name" ? "" : what; show(on); };
    return fixed("saver", [v, was, what === "name", twin?.name], () => {
      if (what === "name") {
        return div("save", el("b", "Name of the view"), field("view:name", suggest(v), "Name of the view", save), button("Save", save, "main"), button("Cancel", () => { what = "filter"; delete drafts["view:name"]; draw(); }));
      }
      if (twin) return div("save", el("b", `This is your view “${twin.name}”.`), button("Open it", () => { what = ""; show(twin.name); }, "main"), button("Cancel", back));
      return div("save", el("b", was ? `“${was.name}”, changed` : "Keep this as a view?"), was ? button(`Change “${was.name}”`, change, "main") : null,
        button(was ? "Save as a new view" : "Save as a view", () => { what = "name"; draw(); }, was ? "" : "main"), button(was ? "Put back" : "Clear", back));
    });
  }

  /** On the Settings page: names, places and Delete, and under them what the last change did, with its Undo. */
  const settings = () => [fixed("editor", views().map((v) => v), () => div("editor", el("b", "Views on this phone"), views().length ? null : el("p", "None yet. Filter, on All projects, makes one.", "st"), ...views().map((v, at, all) => {
    const small = (words, press, label, off) => { const b = button(words, press); b.setAttribute("aria-label", `${label}: ${v.name}`); b.disabled = !!off; return b; };
    return div("ed", field(typedKey(v.name), v.name, "Name", rename), small("↑", () => move(v, at, -1), "Move up", !at), small("↓", () => move(v, at, 1), "Move down", at === all.length - 1), small("✕", () => remove(v, at), "Delete"));
  }), button("Done", async () => { if ((await rename()) && leaf?.type === "settings") up(); }, "main"))), ...(said ? [fixed("view-said", said.words, undone)] : [])];
  const undone = () => div("save", el("b", said.words), button("Undo", () => run(said.back, "", said)), button("OK", () => { said = null; draw(); }));

  const titleOf = (x) => (x.type === "card" ? cardName(x.raw) : x.type === "project" ? x.raw.name : x.private && x.type !== "topic" ? `A private ${x.type === "fin" ? "report" : "message"}. Read it ${ON_MAC}.`
    : x.type === "msgs" ? headline(x.raw.text) : x.raw.title);
  // a topic or card opens one level under All projects, so Back comes here; a project is a level of the list itself
  const go = (x) => (whereAsked(x.raw) ? null : x.type === "project" ? level(x.raw.project) : x.type === "topic" ? level(ALL, x.raw.id) : x.type === "card" ? openCard(ALL, null, x.raw.id) : level(ALL, null, { id: x.raw.id, type: x.type }));

  /** A topic that is done: what came out and how to see it, whole, with its buttons under it. */
  function over(x, v) {
    const day = `${x.status === "signed" ? "OK " : ""}${when(x.at)}`, where = v.group === "project" ? "" : x.projectName || "No project";
    return fixed(`view:${x.id}`, [x.raw.id, x.raw.title, where, x.out, x.see, x.kept, day, doneSig(x.raw)], () => {
      const b = put(button(undefined, () => go(x), "row"), put(el("span", undefined, "t"), el("b", x.raw.title), el("span", x.out, "sub"), x.see ? el("span", `See it: ${x.see}`, "sub see") : null, x.kept ? el("span", x.kept, "sub see") : null, where ? el("span", where, "sub") : null), el("span", day, "s"));
      b.dataset.id = x.id;
      return div("over", b, ...doneButtons(x.raw), ...(x.raw.pressed ?? []).filter((p) => p.do === "not-right" || p.state === "unused").map(pressEntry));
    });
  }

  /** "OK to all", beside the name of a group: it signs those of it that are on the screen. A project needs an id for it, which an older server doesn't send. */
  function allOf(some, got) {
    const ok = rules.allOk(some, got.all);
    if (!ok || LOCAL) return null;
    const of = ok.of.map(({ project, until, ids }) => [some.find((x) => x.project === project).owner, [until, ...ids].join(" ")]), key = `all:${ok.of.map((p) => p.project).join()}`;
    return of.every(([p]) => p.id) ? put(el("span", undefined, "all"), signButton(key, ok.label, of.map(([p, until]) => [p.id, until]), false, of.flatMap(([p]) => p.pressed ?? [])), signs.get(key)?.why ? el("span", signs.get(key).why, "st no") : null) : null;
  }

  /** A job, which a press unfolds, or a test run or going live: nothing to press. */
  const openJob = (id) => level(null, null, { id, type: "job" }, wide.matches);
  const folding = (b, key) => { b.setAttribute("aria-expanded", open.has(key)); return b; };
  const runLine = (x) => fixed(`view:${x.id}`, [x.title, x.run, x.job && open.has(stepsKey(x))], () => put(x.job ? folding(button(undefined, toggle(stepsKey(x)), "row"), stepsKey(x)) : el("div", undefined, "row"), el("span", "●", `mark ${x.status}`),
    put(el("span", undefined, "t"), el("span", x.title), x.run.sub ? el("span", x.run.sub, x.run.long ? "sub long" : "sub") : null), el("span", x.run.side, "s")));

  /** By the clock: one folded line. In it the jobs until tomorrow evening, how many checks the desk has, and the small jobs in one line. */
  const clockLines = (c) => (c && (c.rows.length || c.small || c.checks) ? foldLine("queue:clock", "By the clock", c.next ? `next ${c.next} · ${c.n}` : `${c.n}`, c.tail, () => [
    fixed("queue:clock:rows", c, () => put(el("div", undefined, "insteps"),
      c.rows.length ? el("p", "Until tomorrow evening", "st") : null,
      ...c.rows.flatMap((r) => [r.day ? el("p", r.day, "st") : null, put(button(undefined, () => openJob(r.job), "step"), el("span", r.time, "st"), put(el("span", undefined, "t"), el("span", r.name), r.usual ? el("span", r.usual, "st usual") : null))]),
      ...[c.checks, c.small].filter(Boolean).map((words) => el("p", words, "st")), link("Open Jobs", () => { place = "jobs"; level(null, null, null, true); })))]) : []);

  /** The small wishes: one folded line. Only how many there are comes here, never their names. */
  const wishLines = (n) => foldLine("queue:wishes", "Small wishes, built together", n, "", () => [empty(`Their names are ${ON_MAC}.`)]);

  /** What the queue counts from: now, or when the Mac was last heard from, so nothing counts on while it is off. */
  const clock = () => Date.parse(data.machines?.find(away)?.at) || Date.now();

  /** In the line-up a press shows the topic's steps, or what is known of a job's run, under its line, and the way to its page. A private one has no steps here. */
  const stepsKey = (x) => `steps:${x.raw?.id ?? x.id}`, unfolds = (x) => x.what === "topic" && !x.run && !x.raw.private && x.raw.steps.length > 0;
  function withSteps(x, v, nr) {
    if (x.job) return [runLine(x), ...(open.has(stepsKey(x)) ? [fixed(stepsKey(x), [x.facts, x.note], () => put(el("div", undefined, "insteps"),
      ...x.facts.map(([name, words]) => put(el("div", undefined, "step"), el("span", name, "t"), el("span", words, "st"))), x.note ? el("p", x.note, "st") : null, link("Open its page", () => openJob(x.job))))] : [])];
    const row = line(x, v, nr, unfolds(x));
    if (!unfolds(x) || !open.has(stepsKey(x))) return [row];
    const steps = rules.stepRows(x.raw, clock());
    return [row, fixed(stepsKey(x), steps, () => put(el("div", undefined, "insteps"), ...steps.map((s) => put(el("div", undefined, "step"), el("span", s.mark, s.mark === "●" ? "tick" : "st"), el("span", s.name, "t"), s.side ? el("span", s.side, "st") : null)),
      link("Open its page", () => go(x))))];
  }

  function line(x, v, nr, steps = false) { // `steps`: a press unfolds them
    if (x.run) return runLine(x);
    if (x.what === "task") return taskItem(x.raw, v.group === "project");
    if (x.out) return over(x, v);
    const topic = x.what === "topic", whole = x.what === "project", title = titleOf(x);
    const where = v.group === "project" || whole ? "" : x.projectName || (x.area && x.area[0].toUpperCase() + x.area.slice(1));
    const time = v.group === "queue" && !x.begins && (x.time || x.after) ? rules.queueWords(x, clock()) : null, grouped = v.group === "status" || v.group === "queue";
    const sub = v.show === "last" ? x.last || NOTHING : topic ? (x.status === "done" ? "" : time?.sub || lineOf(x.raw)) : x.type === "msgs" && !x.private ? who(x.raw) : x.line;
    const card = x.type === "card" && !x.private; // its size and since when it waits stand under its line, as in the other lists
    const side = card ? "" : [topic || whole ? !grouped && rules.STATUS[x.status] : x.private ? "" : KIND[x.what], time?.side || x.at && when(x.at)].filter(Boolean).join(" · ");
    const note = card ? [x.raw.size ? "" : KIND[x.what], cardNote(x.raw)].filter((w, i, all) => w && all.indexOf(w) === i).join(" · ") : rules.lineWords("", { replied: x.raw.replied, result: x.type === "fin" && x.raw.thread?.length });
    return fixed(`view:${x.id}`, [x.raw.id, title, where, sub, side, note, x.what, nr, time?.long, steps && open.has(stepsKey(x))], () => {
      const b = button(undefined, steps ? toggle(stepsKey(x)) : () => go(x), "row"), t = put(el("span", undefined, "t"), el("span", title, card ? "short" : ""), note ? el("span", note, "sub") : null, sub ? el("span", sub, time?.long && v.show !== "last" ? "sub long" : "sub") : null, where ? el("span", where, "sub") : null);
      b.dataset.id = x.id;
      if (steps) b.setAttribute("aria-expanded", open.has(stepsKey(x)));
      return put(b, nr ? el("span", nr, "st") : el("span", x.private ? "●" : MARK[x.what], topic ? `mark ${x.status}` : "st"), t, el("span", side, "s"));
    });
  }

  // --- Move, in the queue: one order for all projects, what it changes before Save, and Save as one press -----------

  let moving = null; // {was, ops, shown, saved: {order, had} once it was sent}: kept by nobody, so it ends with the page
  const refusals = () => (data.projects ?? []).flatMap((p) => p.topics.flatMap((t) => (t.pressed ?? []).filter((x) => x.do === "order" && x.state === "unused").map((x) => x.id)));
  const topicsOf = () => (data.projects ?? []).flatMap((p) => p.topics.map((t) => ({ id: t.id, title: t.title, state: t.state, begins: t.begins, place: t.place, walk: t.time?.walk, waiting: t.waiting, hidden: !!t.private, project: data.lines?.find((l) => l.project === p.project)?.name ?? p.project })));
  function moveList() {
    const topics = topicsOf(), of = new Map(topics.filter((t) => !t.hidden).map((t) => [t.id, t]));
    moving.was ??= topics.filter((t) => t.state === "planned" && !t.begins && !t.hidden).sort((a, b) => a.place - b.place).map((t) => t.id);
    const got = rules.moving(topics, moving, Date.now());
    if (moving.saved?.order === got.was.join()) moving = null; // the Mac has saved it
    if (!moving) return null;
    if (moving.saved && refusals().some((id) => !moving.saved.had.includes(id))) moving.saved = null; // why stands on top of the page
    const press = (id, how) => () => { moving.ops.push([id, how]); moving.saved = null; draw(); };
    const save = async () => {
      const mine = moving, presses = mine.ops.length, had = refusals();
      if (!(await act(got.order[0], "order", `${got.order.join(" ")} / ${got.order.map((id) => got.was.indexOf(id)).join(" ")}`)) || moving !== mine || mine.ops.length !== presses) return;
      mine.saved = { order: got.order.join(), had };
      draw();
    };
    const words = [got.note, ...got.says, moving.saved && !got.note ? "Sent. The Mac takes it within a minute." : ""].filter(Boolean);
    const out = [fixed("move:bar", [words, got.changed, !!moving.saved], () => div("save", ...words.map((w) => el("p", w, "words")),
      got.note ? button("Show it with my moves", () => { moving.was = got.was; moving.saved = null; draw(); }, "main") : got.changed && !moving.saved ? button("Save this order", save, "main") : null,
      button(moving.saved ? "Close" : "Cancel", () => { moving = null; draw(); })))];
    const shown = moving.shown ?? TASKS_SHOWN;
    for (const r of got.rows.slice(0, shown)) {
      const under = [of.get(r.id).project, r.day && (r.day === r.was ? r.day : `${r.day}, was ${r.was}`)].filter(Boolean).join(" · ");
      out.push(fixed(`move:${r.id}`, [r.nr, r.title, under, r.moved], () => {
        const small = (words, how, label) => { const b = button(words, press(r.id, how)); b.setAttribute("aria-label", `${label}: ${r.title}`); return b; };
        return div("ed", el("span", r.nr, "st"), put(el("span", undefined, "t"), el("span", r.title), el("span", under, "sub")), small("Top", "top", "To the top"), small("▲", "up", "Move up"), small("▼", "down", "Move down"));
      }));
    }
    if (got.rows.length > shown) out.push(fixed("move:more", got.rows.length - shown, () => put(el("div", undefined, "more"), link(`${got.rows.length - shown} more`, () => { moving.shown = shown + TASKS_SHOWN; draw(); }))));
    return out;
  }

  /** Which lists this view needs that weren't read. */
  const needsTasks = (v) => rules.kinds(v.what).includes("task") || v.area || v.project === rules.ACTIVE;
  const missing = (v) => noTasks() && needsTasks(v);

  function view(v, got, page = false) { // `page`: a project's own, where nothing is shaped and nothing of All projects belongs
    const out = [], lost = draft && !page ? outside(got) : [];
    if (v.group === "queue" && !page && !LOCAL) {
      const list = moving && moveList();
      if (list) return list;
      out.push(fixed("move", "move", () => div("btns", button("Move", () => { moving = { was: null, ops: [] }; draw(); }))));
    }
    if (lost.length) out.push(...folded("outside", "Waits for you or is due, and isn't in this", lost, (x) => line(x, rules.PLAIN)));
    if (missing(v)) out.push(empty(`${noTasks()} So this list may be short.`));
    const missed = () => got.missed.map((x) => line(x, { ...v, group: "none" })), late = "Due, whatever fits";
    if (got.missed.length > rules.DUE_SHOWN) out.push(...foldLine("missed", late, got.missed.length, "", missed));
    else if (got.missed.length) out.push(sect("due", late, 0), ...missed());
    let room = most.get(MORE) ?? TASKS_SHOWN;
    const why = v.group === "queue" && got.found.map((x) => x.time?.why).find(Boolean);
    let tucked = 0; // in folded groups: they take no room from the others
    if (why) out.push(empty(why));
    // the line-up: on top what runs and how long, test runs among the topics, and the small wishes before what waits
    const lineUp = !page && rules.wholeQueue(v), shut = lineUp && !!data.machines?.some(away);
    // jobs run on Hermes, so they are shown also with the Mac off; the Mac's own then count as from before
    const found = lineUp ? [...got.found, ...(shut ? [] : rules.runThings(projects().flatMap((p) => p.runs ?? []), Date.now())), ...rules.jobThings(data.jobs, Date.now())] : got.found;
    let clocked = lineUp ? rules.byClock(data.jobs, projects().find((p) => p.checks)?.checks, Date.now()) : null;
    let wishes = lineUp ? projects().reduce((n, p) => n + (p.wishes ?? 0), 0) : 0;
    if (lineUp) {
      const said = shut ? ["Your Mac is off or asleep", `This is as it was last heard, ${when(new Date(clock()).toISOString())}.`] : rules.queueHead(found, Date.now(), clocked?.first);
      const head = [said[0], [said[1], clocked?.age].filter(Boolean).join(" ")];
      out.push(fixed("queue:head", head, () => put(el("div"), el("p", head[0]), head[1] ? el("p", head[1], "st") : null)));
    }
    for (const g of rules.arrange(v, found, got.today)) {
      if (g.name === "Waiting" || g.name === "Done") { out.push(...clockLines(clocked), ...wishLines(wishes)); clocked = null; wishes = 0; }
      if (g.folded) {
        const key = `queue:${g.name}`;
        tucked += g.things.length;
        out.push(...foldLine(key, g.name, g.things.length, "", () => capped(key, g.things, (x) => line(x, v))));
        continue;
      }
      const some = g.things.slice(0, room);
      if (!some.length) { if (v.group === "queue") continue; break; }
      if (g.name) out.push(sect(`view:${g.name}`, g.name, g.things.length, allOf(some, got)));
      const first = lineUp && g.numbered && !open.has("queue:planned") && some.length > 1; // of the planned the first, the rest on a press
      out.push(...(first ? some.slice(0, 1) : some).flatMap((x, i) => (lineUp ? withSteps : (...of) => [line(...of)])(x, v, g.numbered ? i + 1 : 0)));
      if (first) tucked += some.length - 1;
      if (first) out.push(fixed("queue:planned", g.things.length, () => put(el("div", undefined, "more"), link(`${g.things.length - 1} more`, toggle("queue:planned")))));
      room -= some.length;
    }
    out.push(...clockLines(clocked), ...wishLines(wishes));
    const shown = most.get(MORE) ?? TASKS_SHOWN;
    if (got.found.length - tucked > shown) out.push(fixed("more:view", got.found.length - tucked - shown, () => put(el("div", undefined, "more"), link(`${got.found.length - tucked - shown} more`, () => { most.set(MORE, shown + TASKS_SHOWN); draw(); }))));
    if (!got.found.length) {
      if (page) out.push(empty("Nothing here now."));
      else out.push(empty("Nothing here now. The line above says what this view looks for."),
        fixed("empty-view", !!draft, () => div("btns", draft ? null : button("Change the filter", () => { what = "filter"; draw(); }), button("Show everything", () => { what = ""; show(""); }))));
    }
    const log = { ...v, status: "signed", group: "none", order: "new" }; // under what is done and waits for an OK: what has it
    const signed = v.what === "topic" && v.status === "done" ? got.all.filter((x) => rules.fits(log, x, got.today)) : [];
    if (signed.length) {
      out.push(...foldLine("signed", rules.STATUS.signed, signed.length, "", () => capped("signed", rules.arrange(log, signed, got.today)[0].things, (x) => line(x, log))));
    }
    if (got.unplaced) {
      const one = got.unplaced === 1, none = [v.place && "place", v.minutes && "time"].filter(Boolean).join(" or ");
      out.push(empty(`${got.unplaced} task${one ? " has" : "s have"} no ${none}, so ${one ? "it isn't" : "they aren't"} listed.`));
    }
    if (got.untold) out.push(empty(`${got.untold} private one${got.untold === 1 ? "" : "s"} may belong here too. ${UNSURE}`));
    return out;
  }

  /** Nothing pressed: what waits for the person, then a line each for what is due, if that is much, and every other task. */
  function everything() {
    const things = thingsOf(data), waits = things.filter((x) => x.id.startsWith("wait:")), row = (t) => taskItem(t, false);
    const once = new Set(things.filter((x) => x.what === "task").map((x) => x.raw.id)), rest = tasks().filter((t) => !t.needs && !putOff(t) && once.has(t.id)); // a question stands for its task
    const stopped = projects().flatMap((p) => p.topics.filter((t) => (viewRules.noCard(t) || deskReads(t)) && !(t.private && t.state === "needs"))); // whether a card says a private one isn't known here
    const stalled = [["needs", "Needs you"], ["stopped", "With the desk"]].flatMap(([list, name]) => { const of = stopped.filter((t) => (viewRules.listed(t) === "needs") === (list === "needs")); return of.length ? [sect(list, `${name} · ${of.length}`, 0), ...of.map((t) => topicLine(t))] : []; });
    const mine = rest.filter((t) => t.state !== "backlog"), back = rest.filter((t) => t.state === "backlog"), { asks, due } = needsMe(waits.length + stopped.length > 0);
    // by where they stand, as on the Mac: fifty at first, over all of them
    const states = Object.keys(rules.TASK_STATES), inOrder = [...mine].sort((a, b) => states.indexOf(a.state) - states.indexOf(b.state)), by = (s) => inOrder.filter((t) => t.state === s);
    const todo = () => capped("rest", inOrder, (t) => [...(by(t.state)[0] === t ? [sect(`rest:${t.state}`, `${rules.TASK_STATES[t.state]} · ${by(t.state).length}`, 0)] : []), row(t)]).flat();
    return [...asks, ...(waits.length ? [sect("waits", `Waits for you ${ON_MAC}`, waits.length), ...waits.map((x) => line(x, { ...rules.PLAIN, group: "none" }))] : []),
      ...due, ...stalled, ...(noTasks() ? [empty(noTasks())] : []), ...taskFold("rest", "All other tasks", inOrder, back, row, todo)];
  }

  /** All of All projects under its name: what wasn't used is on top whatever is pressed, and what is folded is under it. */
  function all() {
    const v = shape(), got = v && worked(v, data);
    return [...head(got?.found.length), ...unusedAnswers(), ...(v ? view(v, got) : everything()), ...foldedAway(v)];
  }

  return { all, choices, clear, fresh, onProject, settings, shape, thingsOf, worked, outside };
})();
