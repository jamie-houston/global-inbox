// Mail on the phone's page: the list of the Mac's Mail tab, the learned rules and the senders to leave. Mail is private: what is read stays
// in this page's memory while Mail is shown, and goes when it is left. None of it is kept on the phone or put in the page's history.
"use strict";

const MAIL_PAST = { archive: "Archived", trash: "Trashed", task: "Made a task", keep: "Kept", ok: "Kept the task", drop: "Task dropped, archived" };
const MAIL_BUCKET = { archive: "Archive", delete: "Delete", flag: "Make a task", keep: "Keep" };
const MAIL_RULES = { id: "rules", name: "What Hermes has learned" }, MAIL_LEAVE = { id: "leave", name: "Senders to leave" };

const mail = {
  got: null, at: null, failed: false, loading: false, open: null, ask: null, note: null, picker: null, later: null, sure: null, checking: false,
  gone: new Set(), errors: new Map(), folds: new Set(), past: [], words: {}, said: {}, queue: Promise.resolve(), waiting: 0, turn: 0,
};

/** Settings, a card or a topic opened over Mail is not Mail. */
const mailShown = () => (leaf ? leaf.type === "mailpage" : place === "mail" && proj === null && !over);

/** Left: what was read of the mail goes. What was typed, and the ids to undo by, are the user's own and stay. */
function mailDrop() {
  Object.assign(mail, { got: null, failed: false, loading: false, open: null, ask: null, note: null, picker: null, later: null, sure: null, said: {}, turn: mail.turn + 1 });
  mail.errors.clear();
}

async function mailLoad() {
  const turn = ++mail.turn;
  mail.loading = true;
  let got = null;
  try {
    const r = await fetch("/mail", { signal: AbortSignal.timeout(LIMIT * 2) });
    if (r.ok) got = await r.json();
  } catch {}
  if (turn !== mail.turn || !mailShown()) return; // left meanwhile, or a newer reading is on its way
  mail.loading = false;
  mail.failed = !got;
  if (got) {
    Object.assign(mail, { got, at: new Date().toISOString() });
    if (!mail.waiting) mail.gone.clear(); // all pressed is in it, and what was put back elsewhere is there again
  }
  draw();
}

/** One press at a time, in the order they were made; the list is read again after the last. `unless`: asked when its turn comes. -> the reply. */
function mailSend(body, path = "/mail", unless = null) {
  const same = JSON.stringify(["mail", { ...body, subject: undefined }]), press = nameOf(same, pressName);
  mail.turn++; // a reading that is under way may be from before this press
  mail.waiting++;
  const reply = mail.queue.then(async () => {
    if (await unless?.()) return { ok: true };
    try {
      const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json", "X-Gi-Page": "answer" }, body: JSON.stringify({ ...body, press }), signal: AbortSignal.timeout(path === "/mail" ? 200000 : LIMIT * 4) });
      const got = await r.json();
      names.delete(same);
      return got;
    } catch {
      return { ok: false, text: "No answer. It may have been done: look again." };
    }
  });
  mail.queue = reply.then(() => {});
  return reply.finally(() => { if (!--mail.waiting && mailShown()) mailLoad(); });
}

function mailNote(text, tasks) {
  mail.note = { text, tasks };
  draw();
}

function mailDecide(items, action, batch) {
  const ids = items.map((i) => i.id), [top] = items, override = !batch && mailRules.overrides(top, action), h = { ids, rule: false };
  for (const id of ids) { mail.gone.add(id); mail.errors.delete(id); }
  mail.past.push(h);
  mail.open = null;
  mail.picker = mail.later = null;
  mail.ask = override && top.rec !== "made" ? { h, action, id: top.id, title: top.title, addr: top.addr, mode: "", titles: null } : null;
  mail.note = mail.ask ? null : { text: `${MAIL_PAST[action]}${batch ? ` ${ids.length}` : ""}.` };
  const failing = (got) => (got.ok ? [] : got.failed ? ids.filter((id) => got.failed.includes(id)) : ids);
  const acted = mailSend({ do: "act", ids, action });
  acted.then((got) => {
    if (got.ok) return;
    const failed = failing(got);
    if (failed.length === ids.length) {
      mail.past = mail.past.filter((x) => x !== h);
      if (mail.ask?.h === h) mail.ask = null;
    } else h.ids = h.ids.filter((id) => !failed.includes(id));
    if (got.text.startsWith("no open")) return mailNote("Already dealt with elsewhere, so it was dropped.");
    for (const id of failed) { mail.gone.delete(id); mail.errors.set(id, got.text); }
    mailNote(`${failed.length} did not go through: ${got.text}`);
  });
  // logged right behind the decision: ignoring the question means "just this one"
  if (override) mailSend({ do: "correct", ids }, "/mail", async () => failing(await acted).length === ids.length).then((got) => { if (!got.ok) mailNote(`The correction was not logged: ${got.text}`); });
  draw();
}

function mailUndo() {
  const h = mail.past.pop();
  if (!h) return;
  mail.ask = null;
  for (const id of h.ids) mail.gone.delete(id);
  mail.note = { text: h.rule ? "The rule stays. Remove it under What Hermes has learned." : "Undone." };
  mailSend({ do: "act", ids: h.ids, action: "undo" }).then((got) => {
    if (!got.ok) mailNote(`Undo failed: ${got.text}`);
    else if (got.tasks?.length) mailNote("The task was not deleted.", got.tasks);
  });
  draw();
}

function mailSnooze(ids, when) {
  mail.open = mail.later = null;
  mailSend({ do: "snooze", ids, when }).then((got) => mailNote(got.ok ? (when === "back" ? "Back on the list." : "Put off.") : `${when === "back" ? "Still put off" : "Not put off"}: ${got.text}`));
}

/** Send feedback: through the box on Messages, by the Mac, which reads the email itself. Only the ids and the words go. */
function mailAsk(ids) {
  const key = ids.join(" "), text = (mail.words[key] ?? "").trim();
  if (!text) return say("Type something first.", true);
  say("Sending…");
  mailSend({ id: data.ask.id, do: "box-on", words: `mail ${key} | ${text}` }, "/topic").then((got) => {
    if (!got.ok) return say(got.text, true);
    (mail.said[key] ??= []).push(text);
    if (mail.words[key]?.trim() === text) delete mail.words[key];
    say(waits());
    load();
    draw();
  });
}

function mailLabels(ids) {
  if (mail.picker) { mail.picker = null; return draw(); }
  const picker = mail.picker = { ids, labels: null, on: [] };
  mailSend({ do: "labels", ids }).then((got) => {
    Object.assign(picker, got.ok && got.labels ? { labels: got.labels, on: got.on } : { error: got.text || "no answer" });
    draw();
  });
  draw();
}

function mailRuleChoose(mode) {
  const a = mail.ask;
  a.mode = mode;
  if (mode === "subject") a.subject = mailRules.defaultSubject(a.title);
  if (!a.titles) {
    delete a.error;
    mailSend({ do: "titles", id: a.id }).then((got) => {
      if (got.ok && got.titles) a.titles = got.titles;
      else a.error = got.text || "no answer";
      draw();
    });
  }
  draw();
}

function mailRuleSave() {
  const a = mail.ask;
  mail.ask = null;
  a.h.rule = true;
  mailSend({ do: "rule", id: a.id, action: a.action, subject: a.mode === "subject" ? a.subject.trim() : null }).then((got) => {
    if (!got.ok) a.h.rule = false;
    mailNote(got.ok ? "Rule saved." : `The rule was not saved: ${got.text}`);
  });
  draw();
}

// --- drawing ---------------------------------------------------------------------------------------------------------

const mailDay = (i) => (i.sent ? new Date(i.sent).toLocaleDateString("en-US", { month: "short", day: "numeric" }) : "");
const mailAsleep = (i) => mail.got.asleep[i.id] > Date.now();

function out(text, url, className) {
  if (!url) return el("span", text, className);
  const a = el("a", `${text} ↗`, className);
  Object.assign(a, { href: url, target: "_blank", rel: "noopener noreferrer" });
  return a;
}

function field(tag, key, words, save, label) {
  const e = el(tag);
  Object.assign(e, { value: words ?? "", maxLength: tag === "input" ? 120 : 3000, placeholder: label, ariaLabel: label });
  if (tag === "textarea") e.rows = 2;
  e.dataset.k = key;
  e.oninput = () => save(e.value);
  return e;
}

const buttons = (...list) => put(el("div", undefined, "btns"), ...list);
const off = (b, is = true) => { b.disabled = is; return b; };

function mailLine(card, indented) {
  const [top] = card.items, key = top.id, more = card.items.length - 1;
  return fixed(`mail:${key}`, [card.items, indented, mail.open === key], () => {
    const b = button(undefined, () => {
      mail.open = mail.open === key ? null : key;
      mail.picker = mail.later = null;
      draw();
    }, `row mrow${indented ? " in" : ""}`);
    b.ariaExpanded = String(mail.open === key);
    return put(b, el("span", undefined, top.level === "routine" ? "mdot no" : "mdot"),
      put(el("span", undefined, "t"), el("b", `${top.title}${more ? ` +${more}` : ""}`), el("span", `${top.sender || top.addr} · ${mail.errors.has(key) ? "did not work" : mailRules.primaryLabel(card)}`, "sub")),
      el("span", mailDay(top), "s"));
  });
}

function mailCard(card) {
  const { items } = card, [top] = items, ids = items.map((i) => i.id), key = ids.join(" "), dated = top.group === "dated", many = items.length > 1 && !dated;
  const error = ids.map((id) => mail.errors.get(id)).find(Boolean), picker = mail.picker;
  const pressed = (data.ask?.pressed ?? []).filter((p) => p.do === "box-on" && p.text.startsWith(`mail ${key} | `));
  return fixed(`mailcard:${top.id}`, [items, error, mail.later === key, picker, mail.said[key], pressed, data.ask?.id], () => {
    const u = mailRules.unsub(card), chips = mailRules.chips(card), first = mailRules.APPROVE[top.rec], hint = mailRules.hint(card);
    const choice = (text, action) => button(text, () => mailDecide(items, action, false));
    const row = [button("Put off", () => { mail.later = mail.later === key ? null : key; draw(); })];
    if (u?.done) row.push(el("span", "Unsubscribed", "st"));
    else if (u?.id) row.push(button("Unsubscribe", () => {
      say("Unsubscribing…");
      mailSend({ do: "unsubscribe", id: u.id }).then((got) => say(got.ok ? "Unsubscribed." : got.text, !got.ok));
    }));
    else if (u) row.push(out(u.label.replace(" ↗", ""), u.url, "btn"));
    row.push(button("Label ▾", () => mailLabels(ids)));
    return put(el("div", undefined, "card"),
      put(el("div", undefined, "by"), el("b", top.sender || top.addr), el("span", top.type), el("span", mailDay(top))),
      many ? el("h3", `${top.sender || top.addr} · ${items.length} emails`) : put(el("h3"), out(top.title, mailRules.mailLink(top.link))),
      ...(many ? items.map((i) => put(el("p", undefined, "fact"), out(i.title, mailRules.mailLink(i.link)))) : []),
      top.addr ? el("p", top.addr, "st") : null,
      top.summary ? el("p", many ? `Latest: ${top.summary}` : top.summary, "words") : null,
      dated && top.detail ? el("p", top.detail) : null,
      top.why ? el("p", `Why: ${top.why}`, "st") : null,
      chips.length ? put(el("p"), ...chips.flatMap((c) => [el("span", c, "chip"), " "])) : null,
      error ? el("p", `That did not work: ${error}`, "st no") : null,
      buttons(button(mailRules.primaryLabel(card), () => mailDecide(items, first, false), "main"),
        ...(dated ? [choice("Drop the task, archive", "drop")] : mailRules.OTHER.filter(([a]) => a !== first).map(([a, label]) => choice(label, a)))),
      hint ? el("p", hint, "st") : null,
      ...(data.ask?.on ? [
        put(el("div", undefined, "write"), field("textarea", `mail:${key}`, mail.words[key], (v) => { mail.words[key] = v; }, "A question, or what to do instead"),
          buttons(button("Send feedback", () => mailAsk(ids)))),
        el("p", "Not a yes. Your words go to the main session with the email; the email stays here.", "st")] : []),
      ...(mail.said[key] ?? []).map((words) => bubble("You", words, "just now")),
      ...pressed.filter((p) => !(mail.said[key] ?? []).includes(p.text.slice(p.text.indexOf(" | ") + 3))).map((p) => pressRow(p).make()),
      buttons(...row),
      mail.later === key ? put(el("div"), el("p", "Put off for", "st"), buttons(...SNOOZES.map(([when, label]) => button(label, () => mailSnooze(ids, when))))) : null,
      picker && picker.ids[0] === top.id ? mailPicker(picker, items) : null);
  });
}

function mailPicker(p, items) {
  if (p.error) return el("p", `Could not load your labels: ${p.error}`, "st no");
  if (!p.labels) return el("p", "Looking…", "st");
  return put(el("div"), el("p", `${items.length > 1 ? `Labels all ${items.length} emails. ` : ""}Your Gmail labels:`, "st"),
    buttons(...p.labels.map((label) => button(p.on.includes(label) ? `✓ ${label}` : label, () => {
      const on = !p.on.includes(label);
      mail.picker = null;
      mailSend({ do: "label", ids: p.ids, label, on }).then((got) => { if (!got.ok) mailNote(`The label was not changed: ${got.text}`); });
      draw();
    }))));
}

/** Under the list: what was just done, and "Always…?" after another choice than the recommended one. */
function mailFoot() {
  const a = mail.ask, note = mail.note;
  return fixed("mail:foot", [note, a && [a.id, a.action, a.mode, a.titles, a.error]], () => {
    const box = el("div");
    box.id = "foot";
    if (note) put(box, el("p", note.text), ...(note.tasks ?? []).map((id) => out("Open it", `${data.tasks?.link ?? ""}${encodeURIComponent(id)}`, "btn")));
    if (!a) return box;
    const verb = mailRules.ALWAYS[a.action];
    if (!a.mode) {
      return put(box, el("p", `${mailRules.PAST[a.action]}. ${verb}:`), buttons(button("this sender", () => mailRuleChoose("sender")), button("this subject…", () => mailRuleChoose("subject")),
        button("Just this one", () => { mail.ask = null; draw(); })));
    }
    const count = el("p", undefined, "st"), yes = button("Yes, always", mailRuleSave, "main"), preview = el("div", undefined, "st");
    const shows = () => {
      const text = a.subject ?? "", hit = a.titles ? mailRules.matching(a.titles, a.mode, text) : [];
      count.textContent = a.error ? `Could not look up this sender: ${a.error}` : !a.titles ? "Looking…"
        : `Last 30 days: ${hit.length} of ${a.titles.length} reviewed from this sender match. ${a.mode === "sender" ? "Urgent mail and mail" : "Mail"} with a deadline still comes to you.`;
      preview.replaceChildren(...hit.slice(0, 8).map((title) => el("div", `• ${title}`)));
      yes.disabled = !a.titles || !mailRules.ruleOk(a.mode, text, a.title);
    };
    shows();
    return put(box, el("p", `${verb} ${a.mode === "sender" ? "mail from" : "these from"} ${a.addr}?`),
      a.mode === "subject" ? field("input", "mail:subject", a.subject, (v) => { a.subject = v; shows(); }, "Subject contains") : null,
      count, preview, buttons(yes, button("Back", () => { a.mode = ""; draw(); })));
  });
}

/** The list is still there, but can't be read now: from when it is. */
const mailOld = () => (mail.failed ? [fixed("mail:old", mail.at, () => el("p", `Can't read your mail now. This list is from ${when(mail.at)}.`, "st no"))] : []);

const mailGate = () => {
  if (!mail.got && !mail.loading && !mail.failed) mailLoad();
  if (mail.got && globalThis.mailRules) return null;
  return [empty(mail.failed ? "Can't read your mail now." : "Reading your mail…"), ...(mail.failed ? [fixed("mail:again", "", () => buttons(button("Try again", () => { mail.failed = false; draw(); })))] : [])];
};

function mailList() {
  const waits_ = mailGate();
  if (waits_) return waits_;
  const cards = mailRules.build(mail.got.items.filter((i) => !mail.gone.has(i.id))), now = cards.filter((c) => !c.items.every(mailAsleep)), later = cards.filter((c) => c.items.every(mailAsleep));
  const tools = fixed("mail:tools", [now.length, mail.checking, mail.past.length], () => put(el("div", undefined, "tools"), el("span", `${now.length} left`),
    off(button(mail.checking ? "Checking…" : "Check now", () => {
      mail.checking = true;
      mailSend({ do: "check" }).then((got) => { mail.checking = false; if (got.ok) draw(); else mailNote(`The check did not finish: ${got.text}`); });
      draw();
    }), mail.checking),
    off(button("Undo", mailUndo), !mail.past.length)));
  const lines = (list, indented) => list.flatMap((c) => [mailLine(c, indented), ...(mail.open === c.items[0].id ? [mailCard(c)] : [])]);
  const out_ = [tools, ...mailOld()];
  if (!now.length) out_.push(empty("No mail to decide."));
  for (const s of mailRules.sections(now, [], new Set(mail.errors.keys()))) {
    const n = s.cards.length + s.batches.reduce((sum, b) => sum + b.cards.length, 0);
    out_.push(fixed(`mail:sect:${s.level}`, n, () => el("div", `${s.name} · ${n}`, `sect${s.level === "now" ? " now" : ""}`)));
    for (const b of s.batches) {
      const shown = mail.folds.has(b.key);
      out_.push(fixed(`mail:batch:${b.key}`, [b.label, b.cards.length, shown, b.items.map((i) => i.id)], () => put(el("div", undefined, "batch"),
        link(`${shown ? "▾" : "▸"} ${b.name} · ${b.items.length}`, () => { if (!mail.folds.delete(b.key)) mail.folds.add(b.key); draw(); }, "fold quiet"),
        button(b.label, () => mailDecide(b.items, b.action, true), "main"))));
      if (shown) out_.push(...lines(b.cards, true));
    }
    out_.push(...lines(s.cards));
  }
  if (later.length) {
    const ids = later.flatMap((c) => c.items.map((i) => i.id));
    out_.push(fixed("mail:later", ids, () => put(el("p", `${later.length} put off. `, "note st"), link("Bring it back", () => mailSnooze(ids, "back")))));
  }
  const n = mail.got.archived_today;
  if (n) out_.push(fixed("mail:archived", n, () => el("p", `Hermes archived ${n} email${n === 1 ? "" : "s"} today by itself.`, "note st")));
  out_.push(fixed("mail:more", "", () => el("div", "Rules and senders", "sect")));
  for (const [page, sub, number] of [[MAIL_RULES, "Your “always” rules, with Remove", mail.got.rules.length], [MAIL_LEAVE, "Mail you never open: unsubscribe, or skip", mail.got.leave.filter((i) => !mail.gone.has(i.id)).length]]) {
    out_.push(fixed(`mail:page:${page.id}`, number, () => put(button(undefined, () => level(null, null, { id: page.id, type: "mailpage" }), "row"),
      put(el("span", undefined, "t"), page.name, el("span", sub, "sub")), el("span", String(number), "s"))));
  }
  out_.push(mailFoot());
  return out_;
}

/** "What Hermes has learned" or "Senders to leave", one level over Mail. */
function mailPage(id) {
  const waits_ = mailGate();
  if (waits_) return waits_;
  const page = id === MAIL_RULES.id ? MAIL_RULES : MAIL_LEAVE;
  const head = fixed(`mail:head:${id}`, "", () => put(el("div"), el("h3", page.name), el("p", id === MAIL_RULES.id
    ? "Made when you press “Always”. Without the rule, such mail comes to you again."
    : "Hermes archives their mail already. Open one in Gmail, unsubscribe there, then press Done.", "st")));
  if (id === MAIL_RULES.id) {
    const rules = mail.got.rules;
    return [head, ...mailOld(), ...(rules.length ? [] : [empty("No rules.")]), ...rules.map((r) => fixed(`mail:rule:${r.id}`, [r, mail.sure === r.id], () => put(el("div", undefined, "ed"),
      put(el("p"), el("b", MAIL_BUCKET[r.bucket] ?? r.bucket), ` · ${r.addr}${r.subject_contains ? ` · subject contains “${r.subject_contains}”` : ""}`),
      el("p", [r.added && when(r.added), r.example && `from “${r.example}”`].filter(Boolean).join(" · "), "st"),
      buttons(button(mail.sure === r.id ? "Remove it?" : "Remove", () => {
        if (mail.sure !== r.id) { mail.sure = r.id; return draw(); }
        mail.sure = null;
        mailSend({ do: "forget", id: r.id }).then((got) => say(got.ok ? "Rule removed." : got.text, !got.ok));
      }))))), mailFoot()];
  }
  const leave = mail.got.leave.filter((i) => !mail.gone.has(i.id));
  return [head, ...mailOld(), ...(leave.length ? [] : [empty("No senders left.")]), ...leave.map((i) => fixed(`mail:leave:${i.id}`, i, () => put(el("div", undefined, "ed"),
    put(el("p"), out(i.title, mailRules.mailLink(i.link))), el("p", i.id, "st"),
    buttons(...[["Done", "done"], ["Skip", "skip"]].map(([label, action]) => button(label, () => {
      mail.gone.add(i.id);
      mailSend({ do: "leave", id: i.id, action }).then((got) => {
        if (!got.ok) mail.gone.delete(i.id);
        say(got.ok ? (action === "done" ? "Done." : "Skipped.") : got.text, !got.ok);
      });
      draw();
    }))))))];
}
