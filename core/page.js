// The phone's page. Anybody's words only ever go in as text (`textContent`), never as HTML; a plan's
// headings and tables are built from its text here, element by element. It works nothing out about who may see what: the server sends only that.
"use strict";

const { FENCE, inParts, planReply } = planRules; // plan.js, loaded before this file: the Mac's Overview tab reads a plan by the same ones
const at = (id) => document.getElementById(id);
const LIMIT = 15000; // a reply not in by then isn't coming: without a limit a dead connection holds up every press and every new list
const KIND = { question: "asks", finished: "is finished", cant: "can't go on", alert: "alert" };
const WHY = {
  answered: "it was already answered", changed: "the plan changed since. It is here again as a new card", closed: "nobody needs an answer any more",
  old: "it was pressed before the phone was last switched on", note: "the Mac can't find the plan's note, so the card stays open",
  private: "a private card is answered on the Mac", empty: "there were no words",
};
// the same for what was pressed on a topic or in a project's box
const WHY_THERE = {
  old: "it was pressed before the phone was last switched on, or the topic is gone", private: "it names something private, so do it on the Mac", empty: "there were no words",
  moved: "the topic had changed by then. Look again", name: "a topic can't be made with that name. There may be one already", open: "a card of it is still open, or its session is working",
  full: "there is no room for it now", broke: "the Mac stopped halfway, so it may have started. Look there first", late: "the day it was put off to had passed", failed: "it went wrong on the Mac",
};
const notUsed = (p) => `Not used: ${(p.do in PRESSED ? WHY_THERE : WHY)[p.why] ?? p.why}.`;
const SORTS = ["Newest first", "Oldest first", "By project"];
const STANDS = { needs: "Needs you", stopped: "Stopped", works: "In progress", blocked: "Blocked", planned: "Planned", idea: "No plan yet", done: "Done" }; // as core/topics.py has them
const SESSION = { works: "works", waits: "waits for you", idle: "is idle", ended: "ended", paused: "paused" };
const wide = matchMedia("(min-width: 700px)"); // a wide screen: the lists at the left, what was picked at the right
const open = new Set(), drafts = {}, marks = {}, picks = {}, plans = {}, sort = { fin: 0, msgs: 0 }, drawn = {}, tops = [];
let data = null, place = "turn", pickedAt = 0, movedAt = 0, kind = "", gone = null, busy = false, sends = 0, quiet = null;
// Where in Projects: the open line (its key, ALL for "All projects", null for the list of them), the topic (its id) and the card,
// report or message that has a page of its own ({id, type}). The page's history holds them too, for the Back button: a level each.
const ALL = 0; // no line's key is a number
let proj = history.state?.proj ?? null, topic = history.state?.topic ?? null, leaf = history.state?.card ?? null, wanted = null, rising = false;
let first = null, shown = null; // on a wide screen: the card open before one is picked; and the id of the one that is on the page
let again = null;
const most = new Map(); // how far each long list is opened
history.scrollRestoration = "manual"; // a level comes back where it was left, which `tops` knows

function el(tag, text, className) {
  const e = document.createElement(tag);
  if (text !== undefined && text !== null) e.textContent = text;
  if (className) e.className = className;
  return e;
}
const put = (parent, ...children) => { parent.append(...children.filter(Boolean)); return parent; };
function button(text, press, className) {
  const b = el("button", text, className);
  b.type = "button";
  b.onclick = press;
  return b;
}
const link = (text, press, more = "") => button(text, press, `link ${more}`);
const count = (n, soft) => (n ? el("span", n, soft ? "n soft" : "n") : null);
const toggle = (key) => () => { if (!open.delete(key)) open.add(key); draw(); };

function when(iso) {
  if (!iso) return ""; // of a private task only that it is there
  const d = new Date(iso), days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(iso).setHours(0, 0, 0, 0)) / 86400000);
  return days < 1 ? d.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" }) : days === 1 ? "Yesterday"
    : d.toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

function ago(iso) {
  const s = Math.max(0, Math.round((Date.now() - Date.parse(iso)) / 1000));
  return s < 120 ? `${s} seconds ago` : s < 7200 ? `${Math.round(s / 60)} min ago` : s < 172800 ? `${Math.round(s / 3600)} hours ago` : `${Math.round(s / 86400)} days ago`;
}

const the = (machine) => `the ${machine.charAt(0).toUpperCase()}${machine.slice(1)}`;
const away = (m) => !m.at || Date.now() - Date.parse(m.at) > 180000; // it says something every minute while it is awake
const waits = () => (data.machines.some(away) ? "Saved. The Mac is shut or offline; it goes in when it is back." : "Saved. The Mac takes it within a minute.");

function say(text, bad = false) {
  const e = at("said");
  e.textContent = text;
  e.className = bad ? "bad" : "";
  clearTimeout(quiet);
  if (text && text !== "Sending…") quiet = setTimeout(() => say(""), bad ? 12000 : 4000);
}

// --- a plan's or a report's text --------------------------------------------

// A web address can be tapped. It is data from a session: only https, in a new tab, and what shows is where it goes, so never a
// link's words, never a name before an @, and a look-alike letter shows as what the browser makes of it.
const ADDRESS = /(https:\/\/[^\s<>"`|“”«»]+)/i;

function address(raw) {
  let url = null;
  try { url = new URL(raw); } catch {}
  if (url?.protocol !== "https:" || url.username || url.password) return raw;
  const a = el("a", url.href === `${raw}/` ? raw : url.href, "web");
  Object.assign(a, { href: url.href, target: "_blank", rel: "noopener noreferrer" });
  return a;
}

/** `words` as text, with each address in them a link. The dot or bracket after one is the sentence's, not the address's. */
function linked(parent, words) {
  String(words).split(ADDRESS).forEach((bit, i) => {
    if (!(i % 2)) return parent.append(bit);
    let cut = bit;
    while (".,;:!?'’‘…*~]}".includes(cut.at(-1)) || (cut.endsWith(")") && cut.split("(").length < cut.split(")").length)) cut = cut.slice(0, -1);
    parent.append(address(cut), bit.slice(cut.length));
  });
  return parent;
}

const topLine = (l) => [l?.mark, l?.text].filter(Boolean).join(" ");

/** A card's lines (`planRules.cardLines`) as paragraphs and lists, with `code`, **bold** and the addresses. */
function laid(lines) {
  const box = el("div", undefined, "laid");
  let list = null;
  for (const l of lines) {
    if (!l.mark) {
      list = null;
      if (!l.gap) box.append(inline(el("p"), l.text));
      continue;
    }
    const kind = /\d/.test(l.mark) ? "OL" : "UL";
    if (list?.tagName !== kind) box.append((list = el(kind.toLowerCase())));
    const item = inline(el("li"), l.text);
    if (kind === "OL") item.value = parseInt(l.mark, 10); // the card's own number, also where one is left out
    list.append(item);
  }
  if (lines.some((l) => l.text?.includes("file:///"))) box.append(el("p", "A file:// address opens on the Mac only.", "st"));
  return box;
}

/** `words` with their `code` and **bold**; a link is its words and, in grey, where it goes. `tap`: not inside a link's own words. */
const MARKED = /(`[^`]+`|\*\*[^*]+\*\*|\[[^\]]*\]\((?:[^()\s]|\([^()\s]*\))*\))/;
function inline(parent, words, tap = true) {
  const plain = (to, bit) => (tap ? linked(to, bit) : put(to, bit));
  words.replace(/\[\[(?:[^\]|]*\|)?([^\]]*)\]\]/g, "$1").split(MARKED).forEach((bit, i) => {
    if (!bit) return;
    if (!(i % 2)) plain(parent, bit);
    else if (bit.startsWith("`")) parent.append(plain(el("code"), bit.slice(1, -1)));
    else if (bit.startsWith("*")) parent.append(inline(el("b"), bit.slice(2, -2), tap));
    else {
      const end = bit.indexOf("](");
      inline(parent, bit.slice(1, end), false).append(" ", put(el("span", undefined, "st"), "(", address(bit.slice(end + 2, -1)), ")"));
    }
  });
  return parent;
}

const ITEM = /^(\s*)(?:[-*+]|(\d+)\.)\s+(.*)$/, ROW = /^\s*\|.*\|\s*$/, HEAD = /^(#{1,6})\s+(.*)$/;
const cells = (line) => line.trim().slice(1, -1).split(/(?<!\\)\|/).map((c) => c.trim().replace(/\\\|/g, "|"));

function markdown(text) {
  const out = el("div", undefined, "text"), lines = String(text).split("\n");
  for (let i = 0; i < lines.length;) {
    const line = lines[i];
    if (FENCE.test(line)) {
      const code = [];
      for (i++; i < lines.length && !FENCE.test(lines[i]); i++) code.push(lines[i]);
      i++;
      out.append(el("pre", code.join("\n")));
    } else if (!line.trim()) {
      i++;
    } else if (HEAD.test(line)) {
      out.append(inline(el("h4"), line.match(HEAD)[2]));
      i++;
    } else if (/^\s*(-{3,}|\*{3,})\s*$/.test(line)) {
      out.append(el("hr"));
      i++;
    } else if (ROW.test(line)) {
      const table = el("table");
      let head = true;
      for (; i < lines.length && ROW.test(lines[i]); i++) {
        if (/^[\s|:-]+$/.test(lines[i])) continue;
        const tr = el("tr");
        for (const c of cells(lines[i])) tr.append(inline(el(head ? "th" : "td"), c));
        table.append(tr);
        head = false;
      }
      out.append(put(el("div", undefined, "tw"), table));
    } else if (ITEM.test(line)) {
      const stack = []; // [indent, list]
      for (; i < lines.length && (ITEM.test(lines[i]) || (/^\s+\S/.test(lines[i]) && !FENCE.test(lines[i]))); i++) {
        const m = lines[i].match(ITEM);
        if (!m) { inline(stack[stack.length - 1][1].lastChild, ` ${lines[i].trim()}`); continue; }
        const indent = m[1].length;
        while (stack.length && indent < stack[stack.length - 1][0]) stack.pop();
        if (!stack.length || indent > stack[stack.length - 1][0]) {
          const ul = el(m[2] ? "ol" : "ul");
          if (m[2]) ul.start = Number(m[2]);
          (stack.length ? stack[stack.length - 1][1].lastChild : out).append(ul);
          stack.push([indent, ul]);
        }
        stack[stack.length - 1][1].append(inline(el("li"), m[3]));
      }
    } else if (/^\s*>/.test(line)) {
      const quoted = [];
      for (; i < lines.length && /^\s*>/.test(lines[i]); i++) quoted.push(lines[i].replace(/^\s*>\s?/, ""));
      out.append(inline(el("blockquote"), quoted.join(" ")));
    } else {
      const words = [line.trim()];
      for (i++; i < lines.length && lines[i].trim() && ![FENCE, HEAD, ROW, ITEM].some((r) => r.test(lines[i])) && !/^\s*>/.test(lines[i]); i++) words.push(lines[i].trim());
      out.append(inline(el("p"), words.join(" ")));
    }
  }
  return out;
}

// --- pressing ----------------------------------------------------------------

/** `keys`: the typed words this press used up. */
async function send(card, words, what = "answer", keys = []) {
  if (busy || Date.now() - pickedAt < 500) return; // the second half of the tap that opened the card was not meant for a button on it
  busy = true;
  sends++;
  say("Sending…");
  try {
    const r = await fetch("/answer", { method: "POST", headers: { "Content-Type": "application/json", "X-Gi-Page": "answer" }, body: JSON.stringify({ id: card.id, words, do: what }), signal: AbortSignal.timeout(LIMIT) });
    const reply = await r.json();
    if (reply.ok) {
      for (const k of keys) delete drafts[k];
      say(waits());
      if (what === "answer") {
        data.cards = data.cards.filter((c) => c.id !== card.id);
        if (leaf?.id === card.id) up(); // back to where it was opened from
      }
      if (what === "snooze") { // under "Put off" at once; the next list has its real end
        card.until = Date.now() / 1000 + 3600;
        open.delete(`snooze:${card.id}`);
        if (leaf?.id === card.id) up();
      }
    } else say(reply.text, true);
  } catch {
    say("No reply, so it may not be saved. If the card is still here, answer again.", true);
  }
  busy = false;
  draw();
  await load();
}

/** A button that sends something else than what is in these boxes waits while there are words there: they would go with the card. */
const unless = (keys, press) => () => (keys.some((k) => (drafts[k] ?? "").trim()) ? say("You typed something: send it, or clear it first", true) : press());

/** A text box that keeps what was typed, however often the list is drawn again. */
function box(key, hint, watch) {
  const t = el("textarea");
  t.dataset.k = key;
  t.rows = 1;
  t.placeholder = hint;
  t.maxLength = 4000;
  t.value = drafts[key] ?? "";
  t.oninput = () => { drafts[key] = t.value; if (watch) watch(); };
  return t;
}

/** A box and its button, which waits for words. */
function wordsRow(key, hint, label, press) {
  const go = button(label, () => press((drafts[key] ?? "").trim()));
  const check = () => { go.disabled = !(drafts[key] ?? "").trim(); };
  const out = put(el("div", undefined, "send"), box(key, hint, check), go);
  check();
  return out;
}

// --- messages to the agent -------------------------------

/** The words and the press's name are kept on the phone until "Sent", so neither a reload nor a lost reply loses them. */
const task = JSON.parse(localStorage.getItem("gi-task") ?? "null") ?? { words: "", id: null };
let going = false, talk = null, asked = 0; // talk: what /sent said last
if (task.words) place = "msgs"; // unsent words are in sight at once

function tell(text, bad) {
  at("note").textContent = text;
  at("note").className = bad ? "no" : "";
}

function taskBox() {
  at("add").disabled = going || !task.words.trim();
  at("task").readOnly = going; // words typed while it is on its way would be emptied with it
}

at("task").value = task.words;
at("task").oninput = () => {
  Object.assign(task, { words: at("task").value, id: null });
  localStorage.setItem("gi-task", JSON.stringify(task));
  tell("");
  taskBox();
};

async function addTask() {
  if (going || !task.words.trim()) return;
  going = true;
  task.id ??= Array.from(crypto.getRandomValues(new Uint32Array(3))).join("-"); // the same when sent again, so it is added once
  localStorage.setItem("gi-task", JSON.stringify(task));
  tell("Sending…");
  taskBox();
  try {
    const r = await fetch("/add", { method: "POST", headers: { "Content-Type": "application/json", "X-Gi-Page": "answer" }, body: JSON.stringify(task), signal: AbortSignal.timeout(LIMIT) });
    const reply = await r.json();
    if (reply.ok) {
      Object.assign(task, { words: "", id: null });
      localStorage.removeItem("gi-task");
      at("task").value = "";
      loadTalk(); // the words appear in the chat
    }
    tell(reply.text, !reply.ok);
  } catch {
    tell("No reply, so it may have been sent.", true);
  }
  going = false;
  taskBox();
}

at("add").onclick = addTask;
at("task").onkeydown = (e) => {
  if (e.key !== "Enter" || e.shiftKey || e.isComposing) return;
  e.preventDefault();
  addTask();
};
taskBox();

/** The chat is drawn from /sent alone: it shows with no list from /waiting. */
async function loadTalk() {
  const n = ++asked;
  try {
    const r = await fetch("/sent", { signal: AbortSignal.timeout(LIMIT) });
    if (!r.ok) return;
    const now = await r.json();
    if (n !== asked) return; // a later one is on its way
    talk = now;
    frame();
  } catch {} // what is shown stays
}

function pair(m) {
  const reply = put(el("div", undefined, m.state === "asks" ? "reply asks" : "reply"), el("p", m.reply));
  if (m.link?.url.startsWith("https:")) {
    const a = el("a", m.link.words);
    Object.assign(a, { href: m.link.url, target: "_blank", rel: "noopener noreferrer" });
    reply.append(a);
  }
  reply.append(el("span", talk.agent, "st"));
  return put(el("div"), el("div", m.words, "say"), reply);
}

let chatSig = "";
/** The last three, and any older one the agent still asks about, newest first under the box. Drawn again only if that changes; the box is not part of it. */
function drawChat() {
  const all = talk?.sent ?? [], older = all.slice(0, -3).filter((m) => m.state !== "asks"), whole = open.has("earlier");
  const shown = whole ? all : all.filter((m) => !older.includes(m));
  const sig = JSON.stringify([talk?.agent, shown, older.length, whole]);
  if (sig === chatSig) return;
  chatSig = sig;
  const earlier = older.length ? put(el("div", undefined, "more"), link(whole ? "Show fewer" : `Show ${older.length} earlier`, toggle("earlier"))) : null;
  at("chat").replaceChildren(...[...shown.map(pair).reverse(), earlier].filter(Boolean));
}

// --- cards -------------------------------------------------------------------

function byLine(c, project) {
  return put(el("div", undefined, "by"), el("b", project), c.from ? el("span", c.from) : null, c.at ? el("span", when(c.at)) : null, c.private ? el("span", "private") : null);
}

const projectOf = (c) => c.project || (c.private ? "Private" : "No project");
const headline = (text) => String(text).split("\n").find((l) => l.trim())?.trim() ?? "";
const afterHeadline = (text) => String(text).split("\n").slice(String(text).split("\n").findIndex((l) => l.trim()) + 1).join("\n").trim();

const saidBy = (who, words) => linked(put(el("p", undefined, "words"), el("b", who)), words);

function thread(card) {
  const sent = data.pressed.filter((p) => p.card === card.id && p.do === "discuss" && p.state !== "taken");
  if (!card.thread.length && !sent.length) return null;
  const out = el("div");
  for (const m of card.thread) out.append(saidBy(m.you ? "You: " : "Reply: ", m.text));
  for (const p of sent) {
    out.append(saidBy("You: ", p.text || "(no words)"),
      p.state === "waiting" ? el("p", waits(), "st wait") : el("p", `Not used: ${WHY[p.why] ?? p.why}.`, "st no"));
  }
  return out;
}

const discuss = (card, key) => link("Discuss", () => send(card, (drafts[key] ?? "").trim(), "discuss", [key]), "quiet");

const SNOOZES = [["hour", "1 hour"], ["day", "Tomorrow"], ["week", "1 week"], ["month", "1 month"]]; // as the Mac's buttons
const choicesRow = (list, press, now) => put(el("div", undefined, "btns"), ...list.map(([value, words]) => button(words, () => press(value), now === value ? "on" : "")));

/** A question's or plan's Discuss and Snooze, and the times under them once Snooze is pressed. */
function cardFoot(c, key, later = "Snooze") {
  const fold = `snooze:${c.id}`;
  return [put(el("div", undefined, "foot"), discuss(c, key), link(later, toggle(fold), "quiet")),
    open.has(fold) ? choicesRow(SNOOZES, (when) => unless([key], () => send(c, when, "snooze"))()) : null];
}

function cardNode(c) {
  const out = el("section", undefined, "card"), key = `w:${c.id}`;
  if (c.private) {
    return put(out, byLine(c, projectOf(c)), el("h3", "A private card"),
      el("p", c.rec ? "Its words stay on the Mac. Answer it there." : `A private task has a question. Answer it on ${the(c.machine)}.`));
  }
  const answer = (words) => send(c, words, "answer", [key]);
  out.append(byLine(c, projectOf(c)));
  if (later(c)) out.append(el("p", `Put off until ${dayWords(c.until)}. Answering it brings it back.`, "st wait"));
  if (c.rec && c.kind === "plan") return put(out, ...planNodes(c));
  if (c.kind === "send" || c.kind === "heard") return put(out, ...guestNodes(c));
  if (!c.rec) { // one of gi's own tasks
    out.append(el("p", `${c.from} ${KIND[c.kind] ?? c.kind}: ${c.title}`, "st"), linked(el("p", undefined, "words"), c.text), ...(c.proof ? [linked(el("p", undefined, "st"), c.proof)] : []));
  } else {
    const [first, ...rest] = planRules.cardLines(c.text);
    out.append(inline(el("h3"), topLine(first)));
    if (rest.length) out.append(laid(rest));
    if (c.title) out.append(el("p", `Task: ${c.title}`, "st"));
  }
  const talk = c.rec ? thread(c) : null;
  if (talk) out.append(talk);
  const choices = !c.rec ? c.choices.map((x) => [x === "close" && c.kind !== "question" ? "Close it" : x, x])
    : c.kind === "yesno" ? [["Yes", "yes"], ["No", "no"]] : c.kind === "todo" ? [["It works", "it works"]] : c.choices.map((x) => [x, x]);
  if (choices.length) {
    const row = el("div", undefined, "btns");
    choices.forEach(([label, value], i) => {
      const best = c.rec && c.recommended === i, b = button(label, unless([key], () => send(c, value)), best ? "main" : "");
      if (best) b.append(el("span", "recommended", "rec"));
      row.append(b);
    });
    out.append(row);
  }
  out.append(wordsRow(key, choices.length ? "Or say it in your own words" : "Your answer", "Send", answer));
  return c.rec ? put(out, ...cardFoot(c, key)) : out;
}

/** What is sent to the person outside, and what they answered (`core/guest.py`). Somebody else's words: as plain text, so none of it is a link or hidden. */
function guestNodes(c) {
  const key = `w:${c.heard ?? c.id}`, [head, ...rest] = c.text.split("\n\n"), out = [el("h3", headline(head)), el("p", afterHeadline(head), "words")];
  if (rest.length) out.push(el("blockquote", rest.join("\n\n"), "words"));
  if (c.summary.length) out.push(put(el("ul"), ...c.summary.map((s) => put(el("li"), `${s.split("\n")[0]} `, el("b", s.split("\n").slice(1).join(" "))))));
  const row = c.choices.map((x, i) => button(x, unless([key], () => send(c, x)), i ? "" : "main"));
  return [...out, thread(c), put(el("div", undefined, "btns"), ...row),
    wordsRow(key, "What should be different?", "Change", (words) => send(c, `Change: ${words}`, "answer", [key])), ...cardFoot(c, key, "Later")];
}

function planNodes(c) {
  const key = `w:${c.id}`, text = plans[c.id], out = [c.title ? el("h3", `Plan: ${c.title}`) : linked(el("h3"), headline(c.text))];
  if (c.title) out.push(linked(el("p", undefined, "words"), c.text));
  if (c.summary.length) out.push(put(el("ul"), ...c.summary.map((s) => linked(el("li"), s))));
  const talk = thread(c);
  if (talk) out.push(talk);
  const beside = () => Object.entries(marks[c.id] ?? {}).filter(([, m]) => m === "Change" || m === "Ask").map(([i]) => `v:${c.id}:${i}`); // the parts' boxes in sight
  const change = wordsRow(key, "What should be different?", "Change", (words) => unless(beside(), () => send(c, `Change: ${words}`, "answer", [key]))());
  const foot = cardFoot(c, key).filter(Boolean);
  if (!c.plan) return [...out, el("p", "Read this one on the Mac.", "st wait"), change, ...foot];
  if (text === undefined) return [...out, el("p", "Loading the plan…", "st"), change, ...foot];
  if (text === null) return [...out, el("p", "Can't fetch the plan's text now.", "st wait"), link("Try again", () => { delete plans[c.id]; draw(); }), change, ...foot];
  const form = inParts(text);
  if (!form) return [...out, markdown(text), change, approveBar("Read it to the end, then approve", "Approve", unless([key], () => send(c, "Approved", "answer", [key]))), ...foot];

  const mine = (marks[c.id] ??= {}), chosen = (picks[c.id] ??= {}), note = (i) => `v:${c.id}:${i}`;
  out.push(el("h4", "What is in it"));
  form.parts.forEach(([name, body], i) => {
    const fold = `part:${c.id}:${i}`, shown = open.has(fold);
    const part = put(el("div", undefined, "part"), put(button(undefined, toggle(fold), "head"), el("span", i + 1, "st"), el("span", `${name} ${shown ? "▴" : "▾"}`)));
    const three = el("div", undefined, "three");
    for (const word of ["OK", "Change", "Ask"]) {
      three.append(button(word, () => { mine[i] = mine[i] === word ? undefined : word; draw(); }, mine[i] === word ? "on" : ""));
    }
    part.append(three);
    if (mine[i] === "Change" || mine[i] === "Ask") part.append(box(note(i), mine[i] === "Ask" ? "What do you want to know?" : "What should be different?"));
    if (shown) part.append(put(el("div", undefined, "d"), markdown(body)));
    out.push(part);
  });
  if (form.choices.length) out.push(el("h4", "Choices for you"));
  form.choices.forEach(([question, options], i) => {
    const row = el("div", undefined, "btns");
    options.forEach((option, j) => {
      const b = button(option, () => { chosen[i] = j; draw(); }, (chosen[i] ?? 0) === j ? "on" : "");
      if (!j) b.append(el("span", "recommended", "rec"));
      row.append(b);
    });
    out.push(linked(el("p"), question), row);
  });
  if (form.rest) {
    const fold = `rest:${c.id}`;
    out.push(link(open.has(fold) ? "Hide the rest of the plan" : "Read the rest of the plan", toggle(fold)));
    if (open.has(fold)) out.push(markdown(form.rest));
  }
  const notes = form.parts.map((_, i) => note(i));
  const reply = () => planReply(form, (i) => mine[i], (i) => drafts[note(i)], (i) => chosen[i]); // at the press: typing draws nothing
  const yes = reply().approve === undefined ? null : ["Approve", unless([key], () => send(c, reply().approve, "answer", notes))];
  out.push(approveBar(reply().words, reply().label, unless([key], () => send(c, reply().answer, "answer", notes)), yes));
  return [...out, el("p", "Or change the plan as a whole:", "st"), change, ...foot];
}

const approveBar = (words, label, press, yes) => put(el("div", undefined, "bar"), el("span", words), button(label, press, "main"), yes ? button(...yes) : null);

function finNode(f) {
  const out = el("section", undefined, "card");
  out.append(byLine(f, projectOf(f)));
  if (f.private) return put(out, el("h3", "A private report"), el("p", "Its words stay on the Mac. Read it there."));
  out.append(el("h3", f.title));
  if (f.left) out.append(linked(put(el("p"), el("b", "Left for you: ")), f.left));
  const fold = `rep:${f.id}`;
  out.append(link(open.has(fold) ? "Hide the report" : "Read the whole report", toggle(fold)));
  if (open.has(fold)) out.append(markdown(f.text));
  return out;
}

const who = (m) => (m.kind === "answer" || m.kind === "discuss" ? "you" : "to you");

function msgNode(m) {
  const out = put(el("section", undefined, "card"), byLine(m, projectOf(m)));
  if (m.private) return put(out, el("h3", "A private message"), el("p", "Its words stay on the Mac. Read it there."));
  out.append(el("p", who(m), "st"), el("p", m.text, "words"));
  if (m.about) out.append(el("p", `About: ${m.about}`, "st"));
  if (m.came) out.append(put(el("p", undefined, "words"), el("b", "Came back: "), m.came));
  const card = m.card && data.cards.find((c) => c.id === m.card);
  return put(out, put(el("div", undefined, "foot"), card ? link("Open its card", () => inNeeds(card.id, "card")) : null,
    m.kind === "report" ? link("Read the report", () => inNeeds(m.id, "fin")) : null));
}

function pressedNode(p) {
  const out = put(el("div", undefined, "card"), put(el("div", undefined, "by"), el("b", p.project || "No project"), el("span", when(p.at))));
  out.dataset.id = p.id;
  if (p.title) out.append(el("p", p.title));
  const [did, words] = p.do in PRESSED ? pressedWords(p) : p.do === "snooze" ? ["You snoozed it: ", SNOOZES.find(([value]) => value === p.text)?.[1] ?? p.text]
    : [p.do === "discuss" ? "You said: " : "You answered: ", p.text || "(no words)"];
  out.append(put(el("p", undefined, "words"), el("b", did), words));
  out.append(p.state === "waiting" ? el("p", waits(), "st wait") : p.state === "taken" ? el("p", "The Mac has it.", "st") : el("p", notUsed(p), "st no"));
  return out;
}

// --- where in Projects: the list, one line of it, one topic, one card ----------

/** The levels down to here, the first first: what the history holds, one each. A card from the search or a message has none above it. */
const levels = (p, t, c) => [p !== null && { proj: p }, t && { proj: p, topic: t }, c && { proj: p, topic: t, card: c }].filter(Boolean);
const enter = (path, from) => path.slice(from).forEach((s, i) => history.pushState({ ...s, depth: from + i + 1 }, ""));
const below = (path, depth) => {
  const s = history.state, here = path[depth - 1];
  return path.length > depth && here.proj === s.proj && (here.topic ?? null) === (s.topic ?? null) && here.card?.id === s.card?.id;
};
const spot = () => [scrollY, at("side").scrollTop];
const backTo = ([y, side] = [0, 0]) => { scrollTo(0, y); at("side").scrollTop = side; };

/** Open this line (ALL: All projects; null: the list of them), topic or card. The history gets the levels above it, so Back goes up one. */
function level(p, t = null, c = null) {
  if (rising) return; // Back is on its way, and where this would start from isn't known yet
  const depth = history.state?.depth ?? 0, path = levels(p, t, c);
  tops[depth] = spot();
  if (wanted) wanted = path;
  else if (depth && !below(path, depth)) rewind(path, depth);
  else enter(path, depth);
  [proj, topic, leaf, kind, first] = [p, t, c, "", null];
  if (c) pickedAt = Date.now();
  else at("search").value = "";
  draw();
  if (!wide.matches) scrollTo(0, 0);
  at("side").scrollTop = 0;
}

/** Leave the levels the history holds, then put the new ones on. Asked again before the history is there, only where it goes changes:
 *  a second `go` would leave the page. */
function rewind(path, depth) {
  const going = wanted;
  wanted = path;
  if (!going) history.go(-depth);
}

function up() {
  if (rising || wanted) return; // pressed twice: once is up one level, twice could leave the page
  if (history.state?.depth) {
    rising = true;
    return history.back();
  }
  if (leaf) leaf = null; else if (topic) topic = null; else proj = null; // shown without a way to it, as after the screen became wide
  draw();
}

addEventListener("popstate", (e) => {
  rising = false;
  if (wanted) { // on the way to somewhere else: now that the old levels are left, put the new ones on
    enter(wanted, 0);
    wanted = null;
    return;
  }
  [proj, topic, leaf] = [e.state?.proj ?? null, e.state?.topic ?? null, e.state?.card ?? null];
  first = null;
  draw();
  backTo(tops[e.state?.depth ?? 0]);
});

/** A card or report, in "All projects": where a message's link goes. */
function inNeeds(id, type) {
  place = "turn";
  phoneViews.clear(); // a view might not have it
  at("search").value = ""; // or All projects would be hidden behind the results, and Back would show them again
  if (type === "fin") open.add("fin");
  if (data.cards.some((c) => c.id === id && later(c))) open.add("off");
  level(ALL, null, { id, type });
}

const projects = () => data.projects ?? [];
const lines = () => data.lines ?? [];
const lineKey = (l) => l.project ?? (l.area ? `area:${l.area}` : ""); // as the Mac's tab has it
const lineAt = (key) => lines().find((l) => lineKey(l) === key);
/** `key` ALL: opened from All projects, whichever project it is on. */
const topicOf = (key, id) => projects().filter((p) => key === ALL || (p.project ?? "") === key).flatMap((p) => p.topics).find((t) => t.id === id);
const cardsBy = (ids) => ids.map((id) => data.cards.find((c) => c.id === id)).filter(Boolean);
const stepsDone = (t) => (t.steps.length ? `${t.steps.filter((s) => s.done).length} of ${t.steps.length} step${t.steps.length > 1 ? "s" : ""}` : "");
const howLong = (s) => (s >= 86400 ? `${Math.floor(s / 86400)} day${s < 172800 ? "" : "s"}` : s >= 3600 ? `${Math.floor(s / 3600)} hour${s < 7200 ? "" : "s"}` : `${Math.max(1, Math.floor(s / 60))} min`);

/** Why it stands there. How long a session has sat idle is counted to when the Mac was last heard. */
function lineOf(t) {
  if (t.answered) return "You answered. The Mac hasn't taken it yet.";
  const heard = data.machines[0]?.at;
  return t.since && heard ? t.line.replace("sat idle,", `sat idle for ${howLong(Date.parse(heard) / 1000 - t.since)},`) : t.line;
}

const cardName = (c) => (c.private ? "A private card. Answer it on the Mac." : c.kind === "plan" && c.title ? c.title : topLine(planRules.cardLines(c.text)[0]).replaceAll("**", ""));

/** A line of a list: a press gives it a page of its own, one level under where it is pressed. */
function row(x, type, noProject) {
  const b = button(undefined, () => {
    const loose = at("search").value.trim() || place === "msgs"; // from the search or a message: Back comes there again
    level(loose ? null : proj ?? ALL, loose ? null : topic, { id: x.id, type });
  }, "row"), t = el("span", undefined, "t");
  b.dataset.id = x.id;
  const sub = (words) => { if (words) t.append(el("span", words, "sub")); };
  if (type === "card") {
    b.append(el("span", undefined, "dot"));
    t.append(cardName(x));
    sub([noProject ? "" : projectOf(x), x.waiting ? "awaiting a reply" : "", later(x) ? `put off until ${dayWords(x.until)}` : ""].filter(Boolean).join(" · "));
    return put(b, t, el("span", x.kind === "plan" ? "Plan" : when(x.at), "s"));
  }
  b.append(el("span", type === "fin" ? "✓" : "›", type === "fin" ? "tick" : "st"));
  t.append(x.private ? `A private ${type === "fin" ? "report" : "message"}. Read it on the Mac.` : type === "fin" ? x.title : headline(x.text));
  sub([noProject ? "" : x.project, type === "msgs" && !x.private ? who(x) : ""].filter(Boolean).join(" · "));
  return put(b, t, el("span", when(x.at), "s"));
}

const NODES = { card: cardNode, fin: finNode, msgs: msgNode };

/** What one line of a list is, by name, and all it is drawn from: it is drawn again only if that changes. */
const item = (x, type, noProject) => ({ key: `row:${type}:${x.id}`, sig: JSON.stringify([x, noProject, when(x.at)]), make: () => row(x, type, noProject) });

function node(x, type) {
  if (type === "card" && x.plan && plans[x.id] === undefined) fetchPlan(x.id);
  const mine = data.pressed.filter((p) => p.card === x.id);
  const sig = [x, mine, mine.length && waits(), [...open].filter((k) => k.includes(x.id)), marks[x.id], picks[x.id], plans[x.id] !== undefined && plans[x.id] !== null, plans[x.id] === null,
    type === "msgs" && data.cards.some((c) => c.id === x.card)];
  return { key: `open:${type}:${x.id}`, sig: JSON.stringify(sig), make: () => NODES[type](x) };
}

const fixed = (key, sig, make) => ({ key, sig: JSON.stringify(sig), make });
const sect = (key, name, n, extra) => fixed(`sect:${key}`, [name, n, extra?.textContent], () => {
  const out = put(el("div", undefined, "sect"), put(el("b", name), count(n, true)), extra);
  out.dataset.sect = key;
  return out;
});
const empty = (words) => fixed(`empty:${words}`, words, () => el("p", words, "empty"));
const more = (key, words) => fixed(`more:${key}`, words, () => put(el("div", undefined, "more"), link(words, toggle(key))));

function sorted(key, list) { // they come newest first
  const n = sort[key], out = [...list];
  return n === 1 ? out.reverse() : n === 2 ? out.sort((a, b) => (a.project || "").localeCompare(b.project || "")) : out;
}
const sorter = (key) => link(`${SORTS[sort[key]]} ▾`, () => { sort[key] = (sort[key] + 1) % SORTS.length; draw(); }, "quiet");

const later = (c) => c.rec && c.until * 1000 > Date.now();
const dayWords = (seconds) => new Date(seconds * 1000).toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });
const needs = () => data.cards.filter((c) => !later(c));
// The tasks, as the server gave them: in the order of All tasks, each saying if it needs the person (`needs`) and if it is due (`due_now`).
const tasks = () => data.tasks?.list ?? [];
const forMe = () => tasks().filter((t) => t.needs);
const number = () => needs().filter((c) => !c.waiting).length + forMe().length; // a card that waits for a session's reply isn't counted
const isTask = (x) => x.due_now !== undefined;

/** A project's cards, the plans first, then the one that waited longest; its tasks after them, as they came. */
const rank = (x) => (isTask(x) ? 1 : x.waiting ? 2 : 0); // a card that waits for a reply comes last
const urgent = (list) => list.sort((a, b) => rank(a) - rank(b) || (isTask(a) ? 0 : (b.kind === "plan") - (a.kind === "plan") || Date.parse(a.at) - Date.parse(b.at)));

/** By project, the one with the fewest first, so many from one never bury another's; one with nothing but cards that wait for a reply
 *  comes last. [project, its cards, those shown, how many are in the number] */
function groups(cards, name = "group") {
  const by = new Map(), of = (x) => (isTask(x) ? x.under ?? lineName(x) : projectOf(x));
  for (const c of cards) by.set(of(c), [...(by.get(of(c)) ?? []), c]);
  const counted = (list) => list.filter((x) => !x.waiting).length;
  return [...by].sort((a, b) => !counted(a[1]) - !counted(b[1]) || a[1].length - b[1].length || a[0].localeCompare(b[0])).map(([project, list]) => {
    urgent(list);
    return [project, list, list.length <= 3 || open.has(`${name}:${project}`) ? list : list.filter((x, i) => i < 2 || x.kind === "plan"), counted(list)];
  });
}

function grouped(cards, name = "group") {
  return groups(cards, name).flatMap(([project, list, some, n]) => {
    const key = `${name}:${project}`;
    return [sect(key, project, n), ...some.map((c) => (isTask(c) ? taskItem(c) : item(c, "card", true))),
      ...(list.length > 3 && (open.has(key) || list.length > some.length) ? [more(key, open.has(key) ? "Show fewer" : `${list.length - some.length} more from ${project}`)] : [])];
  });
}

function folded(key, name, list, inside, extra) {
  const shown = open.has(key);
  return [fixed(`fold:${key}`, [name, list.length, shown, extra?.textContent], () => put(el("div", undefined, "sect"),
    link(`${shown ? "▾" : "▸"} ${name} (${list.length})`, toggle(key), "quiet"), shown ? extra : null)), ...(shown ? list.map(inside) : [])];
}

/** What needs the person on a line. The server says which cards and tasks ("t:" and its id) are its own; a card answered since is gone from them. */
const onLine = (l) => urgent([...cardsBy(l.ids).filter((c) => !later(c)), ...forMe().filter((t) => l.ids.includes(`t:${t.id}`))]);
const itsName = (x) => (isTask(x) ? x.title : cardName(x));
const MOST = 6, CUT = 5; // more than MOST of a state show CUT and "N more", as on the Mac

/** A line of the first level. `n`: how many cards on it need the person; then it says the first, else what `core/one_view.py` gave. */
function lineNode(key, name, n, side, sub, on) {
  return fixed(`line:${key}`, [name, n, side, sub, on], () => put(button(undefined, () => level(key), on ? "pl sel" : "pl"),
    put(el("span", undefined, "l"), put(el("b", name), count(n)), el("span", side, "c")), sub ? el("span", sub, "sub") : null));
}

const stateOf = (l) => (onLine(l).length ? "needs" : l.rest);

function projectLine(l, sel) {
  const mine = onLine(l), state = stateOf(l);
  return lineNode(lineKey(l), l.name, mine.length, l.side, mine.length ? itsName(mine[0]) : state === "done" || state === "tasks" ? "" : l.first, sel === lineKey(l));
}

const heading = (key, words) => fixed(`h:${key}`, words, () => el("h4", words));

/** The first level of Projects: All projects, every project by where it stands, the private ones, and what has no project by its area. */
function firstLevel(sel) {
  const n = number(), all = lines(), own = all.filter((l) => l.project !== null && l.project !== "Private");
  const says = data.pressed.some((p) => p.state === "unused") ? "An answer wasn't used" : n ? "What needs you" : "Nothing needs you"; // it stays in sight
  const out = [lineNode(ALL, "All projects", n, "", says, sel === ALL)];
  for (const [state, name] of data.states ?? []) {
    const mine = own.filter((l) => stateOf(l) === state), key = `st:${state}`;
    if (!mine.length) continue;
    const whole = mine.length <= MOST || open.has(key), part = whole ? mine : mine.filter((l, i) => i < CUT || lineKey(l) === sel);
    out.push(heading(state, `${name} · ${mine.length}`), ...part.map((l) => projectLine(l, sel)),
      ...(mine.length > MOST ? [more(key, whole ? "Show fewer" : `${mine.length - part.length} more`)] : []));
  }
  out.push(...all.filter((l) => l.project === "Private").map((l) => projectLine(l, sel)));
  const areas = all.filter((l) => l.project === null);
  if (areas.length) out.push(heading("areas", "No project, by area"), ...areas.map((l) => projectLine(l, sel)));
  return out;
}

const unusedAnswers = () => data.pressed.filter((p) => p.state === "unused").map(pressed);
const pressed = (p) => fixed(`press:${p.id}`, [p, p.state === "waiting" && waits()], () => pressedNode(p));

/** All projects: its views and what the pressed one shows (page.views.js). */
const allProjects = () => [fixed("head:all", "all", () => put(el("div", undefined, "head"), el("h3", "All projects"))), ...phoneViews.all()];

/** With no view pressed, first what needs the person, by project. `more`: something else that waits stands under it. */
function needsMe(more) {
  const waits = (t) => t.step || t.request; // a subtask and a family request wait for an answer
  const mine = forMe(), due = mine.filter((t) => !waits(t)); // a task that is only due asks less than what waits for an answer
  const cards = [...needs(), ...mine.filter(waits)];
  return [
    ...(cards.length ? grouped(cards) : due.length || more ? [] : [empty("Nothing needs you.")]),
    ...(due.length ? [heading("due", `Due · ${due.length}`), ...grouped(due, "due")] : []),
  ];
}

/** Folded at the end of All projects, whatever is pressed. `view`: the one that is; without it a card that waits for a reply stands above. */
function foldedAway(view) {
  const off = data.cards.filter(later), rest = data.pressed.filter((p) => p.state !== "unused"), replied = view ? needs().filter((c) => c.waiting) : [];
  return [
    ...(replied.length ? folded("replied", "Waiting for a reply", replied, (c) => item(c, "card")) : []),
    ...(data.fin.length && view?.what !== "result" ? folded("fin", "Finished", sorted("fin", data.fin), (f) => item(f, "fin"), sorter("fin")) : []),
    ...(rest.length ? folded("pressed", "You answered", rest, pressed) : []),
    ...(off.length ? folded("off", "Put off", off, (c) => item(c, "card")) : []),
  ];
}

// --- the tasks ---------------------------------------------

const WHERE = { phone: "by phone", computer: "at the computer", home: "at home", errands: "out on errands", online: "online" };
const STATE = { doing: "in progress", waiting: "waiting", backlog: "backlog" };
const TASKS_SHOWN = 50;

/** The line a task is on: its project's, else its area's. */
const lineName = (t) => lineAt(t.under ?? `area:${t.area}`)?.name ?? t.under ?? "No project";

// --- a task's buttons ---------------------------------------

// Which buttons a task has is the server's (`t.do`), and it refuses any other. Here: what each is called, and what its line says once pressed.
const PLACES = ["home", "errands", "phone", "computer", "driving", "online"].map((p) => [p, p]);
const DAYS = [["today", "Today"], ["tomorrow", "Tomorrow"], ["week", "In a week"], ["none", "No date"]];
const DID = {
  done: () => "Done", doing: () => "In progress", off: () => "Not on it", backlog: () => "To the backlog",
  snooze: (v) => `Snoozed: ${SNOOZES.find(([value]) => value === v)?.[1]}`, wait: (v) => `Waiting until ${v}`,
  due: (v) => `Date: ${DAYS.find(([value]) => value === v)?.[1] ?? v}`, context: (v) => `Place: ${v}`,
  "do-it": () => "On your list", "not-now": () => "To the backlog", cant: () => "Can't",
};
const UNDO = 4000, PATIENT = 45000; // ms for Done to be taken back; and for a button's reply, which waits for the change to be made
const presses = new Map(); // task id -> the press on its line: {do, value, name, sent, ok, why, timer}
const unsure = new Map(); // a press with no reply keeps its name, so pressed again it is the same press and is done once

const newName = () => Array.from(crypto.getRandomValues(new Uint32Array(3))).join("-");

function pressTask(t, what, value = "") {
  const was = presses.get(t.id);
  if (was && !was.why) return; // one at a time on a line
  const key = JSON.stringify([t.id, what, value]), p = { key, do: what, value, name: unsure.get(key) ?? newName() };
  presses.set(t.id, p);
  open.delete(`snooze:${t.id}`);
  open.delete(`more:${t.id}`);
  if (what === "done") p.timer = setTimeout(() => sendTask(t.id), UNDO);
  else sendTask(t.id);
  draw();
}

function undo(id) {
  clearTimeout(presses.get(id)?.timer);
  presses.delete(id);
  draw();
}

async function sendTask(id) {
  const p = presses.get(id);
  if (!p || p.sent) return;
  clearTimeout(p.timer);
  p.sent = true;
  // another press on this task: one before it that got no reply is no longer the last word, so pressed once more it is a new press
  for (const key of unsure.keys()) if (key !== p.key && JSON.parse(key)[0] === id) unsure.delete(key);
  sends++; // a list asked for before this is from before it
  if (p.do === "done") movedAt = Date.now(); // its Undo row goes, and all below moves up
  draw();
  try {
    const r = await fetch("/task", { method: "POST", headers: { "Content-Type": "application/json", "X-Gi-Page": "answer" }, keepalive: true,
      body: JSON.stringify({ id, do: p.do, value: p.value, press: p.name }), signal: AbortSignal.timeout(PATIENT) });
    const reply = await r.json();
    unsure.delete(p.key);
    if (reply.ok) {
      p.ok = ++sends; // the line keeps its words until a list asked for after this is here
      await load();
      if (p.do === "done") movedAt = Date.now(); // and now the line
    } else {
      p.why = reply.text;
      say(reply.text, true);
    }
  } catch {
    unsure.set(p.key, p.name);
    p.why = "No reply, so it may have been done. Look again.";
    say(p.why, true);
  }
  draw();
}

/** The page is being left: a Done that waits for Undo goes now. */
const leaving = () => { for (const [id, p] of presses) if (!p.sent) sendTask(id); };
addEventListener("pagehide", leaving);
document.addEventListener("visibilitychange", () => { if (document.hidden) leaving(); });

/** A date and its button, which waits for one. */
function dateRow(t, what, label) {
  const key = `${what}:${t.id}`, input = el("input"), go = button(label, () => pressTask(t, what, drafts[key]));
  Object.assign(input, { type: "date", value: drafts[key] ?? "", min: new Date().toLocaleDateString("en-CA") });
  input.dataset.d = key;
  input.setAttribute("aria-label", label);
  input.oninput = () => { drafts[key] = input.value; go.disabled = !input.value; };
  go.disabled = !input.value;
  return put(el("div", undefined, "send"), input, go);
}

function toTask(t) {
  const go = el("a", data.tasks.words, "web");
  [go.href, go.target, go.rel] = [`${data.tasks.link}${encodeURIComponent(t.id.replace(/^t/, ""))}`, "_blank", "noopener noreferrer"];
  return put(el("div"), go);
}

// Done on a recurring task says which date was seen, so it is closed for that one only
const seen = (t, what) => (what === "done" && t.recurring && !t.request ? t.due ?? t.repeats_on ?? "" : "");

function taskButtons(t) {
  const can = new Set(t.do), out = el("div", undefined, "go"), snooze = `snooze:${t.id}`, rest = `more:${t.id}`;
  const act = (what, words, className) => (can.has(what) ? button(words, () => pressTask(t, what, seen(t, what)), className) : null);
  if (can.has("do-it")) {
    return put(out, put(el("div", undefined, "btns"), act("do-it", "Do it", "main"), act("not-now", "Not now"), act("done", "Done"), act("cant", "Can't")), toTask(t));
  }
  out.append(put(el("div", undefined, "btns"), act("done", "Done", "main"), act("doing", "I'm on it"), act("off", "Not on it"),
    can.has("snooze") ? button("Snooze", toggle(snooze), open.has(snooze) ? "on" : "") : null, button("More", toggle(rest), open.has(rest) ? "on" : "")));
  if (open.has(snooze) && can.has("snooze")) out.append(choicesRow(SNOOZES, (when) => pressTask(t, "snooze", when)));
  if (open.has(rest)) {
    if (can.has("wait")) out.append(el("h4", "Wait until"), dateRow(t, "wait", "Wait"));
    if (can.has("backlog")) out.append(put(el("div", undefined, "btns"), act("backlog", "Move to backlog")));
    if (can.has("due")) out.append(el("h4", "Change date"), choicesRow(DAYS, (v) => pressTask(t, "due", v)), dateRow(t, "due", "Set date"));
    out.append(el("h4", "Change place"), choicesRow(PLACES, (v) => pressTask(t, "context", v), t.context), toTask(t));
  }
  return out;
}

/** Two lines, no columns. A press opens it in its place, with its buttons. `noProject`: under its project's own name. */
function taskItem(t, noProject = true) {
  const key = `task:${t.id}`, on = open.has(key), name = noProject ? "" : lineName(t), p = presses.get(t.id);
  const did = p && !p.why ? `${DID[p.do](p.value)}${p.sent && !p.ok ? ", saving…" : ""}` : "";
  const asleep = (t.asleep ?? 0) > Date.now() ? `snoozed until ${new Date(t.asleep).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })}` : "";
  const sub = [did, name, WHERE[t.context] ?? t.context, t.minutes && `${t.minutes} min`, t.when, STATE[t.state], asleep, t.request && `from ${t.request}`].filter(Boolean).join(" · ");
  const parts = [`snooze:${t.id}`, `more:${t.id}`].map((k) => open.has(k));
  return fixed(key, [t, on, sub, p?.sent, p?.why, parts], () => {
    const b = button(undefined, toggle(key), "row"), words = el("span", undefined, "t");
    b.dataset.id = t.id;
    words.append(t.title);
    if (sub) words.append(el("span", sub, t.late && !did ? "sub late" : "sub"));
    b.append(words);
    // the box is Done, with the same Undo. Where the task has no Done, or it is pressed already, it is only drawn
    const ticked = did && p.do === "done", box = el("span", ticked ? "✓" : "", ticked ? "box tick" : "box");
    const can = !did && t.do.includes("done"), tap = el(can ? "button" : "span", undefined, "tickbox");
    if (can) {
      tap.setAttribute("aria-label", `Done: ${t.title}`);
      // a tap just as the list moved was meant for the line that stood here before
      tap.onclick = () => { if (Date.now() - movedAt >= 500) pressTask(t, "done", seen(t, "done")); };
    }
    const out = put(el("div", undefined, on ? "task on" : "task"), put(el("div", undefined, "line"), put(tap, box), b));
    if (p?.do === "done" && !p.sent) out.append(put(el("div", undefined, "go"), button("Undo", () => undo(t.id))));
    if (p?.why) out.append(el("p", p.why, "st no go"));
    if (on && !did) out.append(taskButtons(t));
    return out;
  });
}

/** The first fifty of a long list, and fifty more at each press. */
function capped(key, list, make) {
  const n = most.get(key) ?? TASKS_SHOWN;
  return [...list.slice(0, n).map(make), ...(list.length > n
    ? [fixed(`more:${key}`, [list.length - n], () => put(el("div", undefined, "more"), link(`${list.length - n} more`, () => { most.set(key, n + TASKS_SHOWN); draw(); })))] : [])];
}

const noTasks = () => (!data.tasks || data.tasks.at ? null : data.tasks.failed ? "Can't read your tasks now." : "Reading your tasks…");

function sessionNode(s, steps) {
  const step = s.step === null || s.step === undefined ? "" : steps.find((x) => x.n === s.step)?.name.split(":")[0].replace("Step", "step");
  const words = [SESSION[s.state] ?? s.state, step ? `on ${step}` : ""].filter(Boolean).join(", ") + (s.role && s.role !== s.name ? ` (${s.role})` : "");
  return put(el("div", undefined, "ses"), el("span", s.state in { ended: 1, paused: 1 } ? "○" : "●", s.state === "works" ? "tick" : "st"),
    put(el("span", s.name, "t"), el("span", words, "sub")));
}

/** Sessions as words: the live ones, the rest folded. */
function sessions(key, list, steps = []) {
  const live = list.filter((s) => !(s.state in { ended: 1, paused: 1 })), old = list.filter((s) => !live.includes(s)), shown = open.has(key);
  return put(el("div"), ...live.map((s) => sessionNode(s, steps)), ...(shown ? old.map((s) => sessionNode(s, steps)) : []),
    old.length ? link(shown ? "Show fewer" : `${old.length} earlier`, toggle(key), "quiet") : null);
}

function topicLine(t, n) {
  const sub = t.state === "idea" ? t.line || STANDS.idea : lineOf(t);
  const side = [t.state === "done" ? "" : stepsDone(t), t.page?.new ? `${t.page.new} new` : ""].filter(Boolean).join(" · ");
  return fixed(`topic:${t.id}`, [t.title, sub, side, t.state, n], () => {
    const mark = n ? el("span", n, "st") : el("span", t.state === "done" ? "✓" : "●", `mark ${t.state}`);
    return put(button(undefined, () => level(proj, t.id), "row"), mark,
      put(el("span", t.title, "t"), sub ? el("span", sub, "sub") : null), el("span", side, "s"));
  });
}

/** A line's page: what needs the person on no topic here, its topics by where they stand, and the sessions on none. */
function projectView(l) {
  const key = lineKey(l), p = projects().find((x) => !l.area && (x.project ?? "") === key) ?? { topics: [], cards: [], sessions: [], queue: false, done: 0 };
  const side = p.topics.length ? `${p.done} of ${p.topics.length} done` : l.side;
  const out = [fixed(`head:${key}`, [l.name, side], () => put(el("div", undefined, "head"), el("h3", l.name), el("span", side, "st")))];
  const b = l.area ? undefined : boxOf(l.project);
  if (b) out.push(...projectBox(b));
  // a card that waits for a session's reply is in no line's `ids`, and stays on its project's page all the same
  const replied = needs().filter((c) => c.waiting && !l.area && (c.private ? "Private" : c.project ?? null) === l.project).map((c) => c.id);
  const under = new Set(p.topics.flatMap((t) => t.cards)), loose = cardsBy([...new Set([...p.cards.map((c) => c.id), ...l.ids, ...replied])]).filter((c) => !under.has(c.id));
  const mine = tasks().filter((t) => (l.project !== null ? t.under === l.project : !t.under && t.area === l.area)), due = mine.filter((t) => t.needs);
  if (loose.length || due.length) out.push(sect("loose", p.topics.length ? "Needs you, on no topic" : "Needs you", 0), ...loose.map((c) => item(c, "card", true)), ...due.map((t) => taskItem(t)));
  for (const [state, name] of Object.entries(STANDS)) {
    const mine = p.topics.filter((t) => t.state === state), ordered = state === "planned" && p.queue;
    if (!mine.length) continue;
    if (state === "done") out.push(...folded(`done:${key}`, `${mine.length} done`, mine, (t) => topicLine(t)));
    else out.push(sect(state, ordered ? "Planned, in this order" : name, 0), ...mine.map((t, i) => topicLine(t, ordered ? i + 1 : 0)));
  }
  const rest = mine.filter((t) => !t.needs), now = rest.filter((t) => t.state !== "backlog"), old = rest.filter((t) => t.state === "backlog");
  if (now.length) out.push(sect("tasks", `Tasks · ${now.length}`, 0), ...capped(`tasks:${key}`, now, (t) => taskItem(t)));
  if (old.length) {
    const unfolded = open.has(`back:${key}`);
    out.push(fixed(`fold:back:${key}`, [old.length, unfolded], () => put(el("div", undefined, "sect"), link(`${unfolded ? "▾" : "▸"} Backlog (${old.length})`, toggle(`back:${key}`), "quiet"))),
      ...(unfolded ? capped(`back:${key}`, old, (t) => taskItem(t)) : []));
  }
  if (!mine.length && !loose.length && !p.topics.length && !p.sessions.length) out.push(empty("Nothing open"));
  if (p.sessions.length) out.push(sect("loose-sessions", "Sessions on no topic", 0),
    fixed(`ses:${key}`, [p.sessions, open.has(`ses:${key}`)], () => sessions(`ses:${key}`, p.sessions)));
  return out;
}

// --- writing and pressing on a topic's page and in a project's box ------------

// Which buttons a topic has is the server's (`t.do`), and both it and the Mac refuse any other. Here: what each is called, in the Mac's words.
const PUT_OFF = [["1", "Put off till tomorrow"], ["7", "Put off a week"], ["30", "Put off a month"]];
const PRESSED = { say: "You: ", ask: "You: ", new: "New topic", start: "Start", room: "When there is room", "room-now": "Start it now", "room-off": "Not any more", done: "Done",
  reopen: "Put it back on the list", first: "First", off: "Put off", unblock: "Not put off any more" };
const sentFrom = {}; // a box's key -> how often its words were saved: it is drawn anew then, and so empty
const names = new Map(); // a press with no reply keeps its name, so pressed again it is the same press: {name, at}
/** Not for ever: pressed again much later it is meant anew, and the old name would be passed over as done. */
function nameOf(same, make) {
  const had = names.get(same);
  if (had && Date.now() - had.at < 600000) return had.name;
  names.set(same, { name: make(), at: Date.now() });
  return names.get(same).name;
}
const pressName = () => Array.from(crypto.getRandomValues(new Uint8Array(12)), (b) => b.toString(16).padStart(2, "0")).join("");

/** [what was pressed, its words] */
function pressedWords(p) {
  if (p.do === "off") return ["You pressed: ", PUT_OFF.find(([days]) => days === p.text)?.[1] ?? PRESSED.off];
  return p.do === "say" || p.do === "ask" ? ["You: ", p.text] : p.text ? [`${PRESSED[p.do]}: `, p.text] : ["You pressed: ", PRESSED[p.do]];
}

function emptied(key, words) {
  if ((drafts[key] ?? "").trim() !== words) return; // more was typed meanwhile
  delete drafts[key];
  sentFrom[key] = (sentFrom[key] ?? 0) + 1;
}

/** `key`: the box whose words these are, emptied once they are saved. */
async function act(id, what, words = "", key = null) {
  if (busy || Date.now() - pickedAt < 500 || Date.now() - movedAt < 500) return;
  busy = true;
  sends++;
  say("Sending…");
  const same = JSON.stringify([id, what, words]), name = nameOf(same, pressName);
  try {
    const r = await fetch("/topic", { method: "POST", headers: { "Content-Type": "application/json", "X-Gi-Page": "answer" }, body: JSON.stringify({ id, do: what, words, press: name }), signal: AbortSignal.timeout(LIMIT) });
    const reply = await r.json();
    names.delete(same);
    if (reply.ok) {
      if (key) emptied(key, words);
      open.delete(`more:${id}`);
      movedAt = Date.now(); // the buttons may stand elsewhere now
      say(kept());
    } else say(reply.text, true);
  } catch {
    say("No reply, so it may not be saved. Press it again: it counts once.", true);
  }
  busy = false;
  draw();
  await load();
}

const kept = () => (data.machines.some(away) ? "Kept. The Mac is asleep; this goes out when it wakes." : "Saved. The Mac takes it within a minute.");

/** To the agent, as the box under Messages: also with the Mac asleep. */
async function addThere(words, key) {
  if (busy) return;
  busy = true;
  say("Sending…");
  const same = JSON.stringify(["add", words]), id = nameOf(same, newName);
  try {
    const r = await fetch("/add", { method: "POST", headers: { "Content-Type": "application/json", "X-Gi-Page": "answer" }, body: JSON.stringify({ words, id }), signal: AbortSignal.timeout(LIMIT) });
    const reply = await r.json();
    names.delete(same);
    if (reply.ok) {
      emptied(key, words);
      loadTalk();
    }
    say(reply.ok ? "Sent. The reply comes under Messages." : reply.text, !reply.ok);
  } catch {
    say("No reply, so it may have been sent. Look under Messages.", true);
  }
  busy = false;
  draw();
}

/** A box with its buttons under it, which wait for words: [[label, press(words)]], the first the main one. */
function wordsBox(key, hint, list) {
  const all = list.map(([label, press], i) => button(label, () => press((drafts[key] ?? "").trim()), i ? "" : "main"));
  const check = () => { for (const b of all) b.disabled = !(drafts[key] ?? "").trim(); };
  const out = put(el("div", undefined, "write"), box(key, hint, check), put(el("div", undefined, "btns"), ...all));
  check();
  return out;
}

const adds = () => `Add as a task: ${talk?.agent ?? "the agent"} picks the project, which may not be this one.`;
const boxOf = (project) => (project ? (data.boxes ?? []).find((b) => b.project === project) : undefined);
const makes = (b, key) => ["New topic", (words) => act(b.id, "new", words, key)];

/** One thing the person wrote, its reply, and what can be done about it. */
function talkNode(x, again, start) {
  return entry(x.fresh, el("b", `You: ${x.text}`), x.at, x.reply ? linked(el("p", undefined, "words"), x.reply) : null,
    x.state === "way" ? el("p", "On its way…", "st") : x.state === "none" ? el("p", ["No answer came.", x.why].filter(Boolean).join(" "), "st") : null,
    x.state === "none" && again ? link("Send again", again) : null, x.needs ? el("p", `This needs work done: ${x.needs}`, "st wait") : null,
    start ? button("Start a session on it", start) : null);
}

/** With Overview shut the Mac is heard but takes nothing in: after some minutes the page says what it waits for. */
const waitsFor = (p) => (!data.machines.some(away) && Date.now() - Date.parse(p.at) > 180000 ? "Kept. The Mac takes it once Overview is open there." : kept());

/** What was pressed and what became of it. That it is on its way is said by the machine that took it, not by whether the Mac is awake. */
function pressRow(p) {
  const [did, words] = pressedWords(p);
  return fixed(`on:${p.id}`, [p, p.state === "waiting" && waitsFor(p), when(p.at)], () => entry(false, put(el("span"), el("b", did), words), p.at,
    p.state === "waiting" ? el("p", waitsFor(p), "st wait") : p.state === "claimed" ? el("p", "On its way…", "st") : el("p", notUsed(p), "st no")));
}

const going_ = (p) => p.state !== "unused";

/** Is something of the person's on its way? Then the page looks more often. */
function underWay() {
  if (!data || data.machines.some(away)) return false;
  const fresh = (x) => Date.now() - Date.parse(x.at) < 600000;
  return [...projects().flatMap((p) => p.topics.map((t) => [t.pressed, t.page?.talk])), ...(data.boxes ?? []).map((b) => [b.pressed, b.quick])]
    .some(([pressed, talk]) => (pressed ?? []).some((p) => going_(p) && fresh(p)) || (talk ?? []).some((x) => x.state === "way" && fresh(x)));
}

/** Under a project's name: the box, what was pressed there, and the quick questions with their replies. */
function projectBox(b) {
  const key = `box:${b.id}`, sent = b.pressed ?? [];
  return [fixed(key, [b.id, sentFrom[key], adds()], () => put(el("div"), wordsBox(key, "A question, a task or a new topic", [["Ask", (words) => act(b.id, "ask", words, key)], ["Add as a task", (words) => addThere(words, key)],
    makes(b, key), ["When there is room", (words) => act(b.id, "room", words, key)]]), el("p", adds(), "st note"))),
  ...b.quick.map((x, i) => fixed(`quick:${b.id}:${i}:${x.at}`, [x, when(x.at)], () => talkNode(x, () => act(b.id, "ask", x.text)))), ...sent.map(pressRow)];
}

/** The box at the bottom of a topic, and its buttons as the Mac has them. */
function topicBox(t) {
  const can = new Set(t.do ?? []), key = `say:${t.id}`, b = boxOf(projects().find((p) => p.topics.includes(t))?.project), rest = `more:${t.id}`, shown = open.has(rest);
  if (!can.size) return [];
  const held = new Set((t.pressed ?? []).filter(going_).map((p) => p.do)); // pressed, and not yet seen on this page
  const one = (what, label, main, words = "") => {
    if (!can.has(what)) return null;
    const out = button(label, () => act(t.id, what, words), main ? "main" : "");
    out.disabled = held.has(what);
    return out;
  };
  const step = t.steps.find((s) => !s.done), plan = !t.steps.length || step?.n === 0;
  const start = !can.has("room-now") && t.state !== "done" && (plan ? t.state !== "needs" : step); // else it is only under a reply that needs work
  return [
    fixed(key, [t.id, b?.id, sentFrom[key]], () => wordsBox(key, "Write here. The reply comes here.", [["Ask", (words) => act(t.id, "say", words, key)], ["Add as a task", (words) => addThere(words, key)], ...(b ? [makes(b, key)] : [])])),
    fixed(`do:${t.id}`, [t.do, [...held], shown, start && [plan, t.page?.next]], () => put(el("div", undefined, "does"),
      put(el("div", undefined, "btns"), start ? one("start", plan ? "Make a plan" : `Start: ${t.page?.next || step.name}`, true) : null, one("room-now", "Start it now", true), one("room-off", "Not any more"),
        one("room", "When there is room"), one("reopen", "Put it back on the list"), can.has("done") ? button(shown ? "Less" : "More", toggle(rest), shown ? "on" : "") : null),
      shown ? put(el("div", undefined, "btns"), one("done", "Done"), one("first", "First"), ...PUT_OFF.map(([days, label]) => one("off", label, false, days)), one("unblock", "Not put off any more")) : null)),
  ];
}

// --- a topic's page: what the Mac's has (`topicView` in the Overview tab's lib.js), from the lines the Mac wrote for this page.
// Nothing is worked out about who may see what: a private word was covered before it left the Mac.
let was = null; // {id, since}: when the open topic had been looked at before this opening, so that what is new stays marked while it is open
const lookedAt = {}; // topic id: the newest new thing that the Mac has been told was seen
const SHOWN = 10; // of what came out and of answers: the newest, and "N more"
const NOTHING_LEFT = /^\W*(nothing|none)( is)?( left)?\W*$/i;

/** Opening a topic is a press: what was on it is seen, on the Mac too. A look alone changes nothing there. */
async function markSeen(t) {
  const page = t.page, newest = page?.new_at ?? "";
  if (!page || document.hidden || (page.since && !page.new) || lookedAt[t.id] === newest) return;
  lookedAt[t.id] = newest;
  try {
    const r = await fetch("/answer", { method: "POST", headers: { "Content-Type": "application/json", "X-Gi-Page": "answer" }, keepalive: true,
      body: JSON.stringify({ id: t.id, do: "seen", words: newest }), signal: AbortSignal.timeout(LIMIT) });
    if (!r.ok) delete lookedAt[t.id];
  } catch {
    delete lookedAt[t.id]; // the next list says it again
  }
}

/** Topics with something new, the newest first, less the one that is open. */
const news = () => projects().flatMap((p) => p.topics.filter((t) => t.page?.new && t.id !== topic).map((t) => ({ p, t })))
  .sort((a, b) => (Date.parse(b.t.page.new_at) || 0) - (Date.parse(a.t.page.new_at) || 0));

/** The bar on top: the way up, and the way to the next topic with something new. Each name is cut off where it doesn't fit, never wrapped. */
function bar(words, press = up) {
  const next = news()[0];
  return fixed(`back:${words}:${press === up}`, [words, next && [next.t.id, next.t.title]], () => put(el("div", undefined, "up"),
    words ? link(`‹ ${words}`, press, "to") : null, next ? link(`Next new: ${next.t.title} ›`, () => level(next.p.project ?? "", next.t.id), "next") : null));
}

/** A folded line of the page and, open, what is under it. */
function fold(key, name, make, sig) {
  const shown = open.has(key);
  return fixed(`fold:${key}`, [name, shown, shown && sig], () => put(el("div"), put(el("div", undefined, "sect"),
    link(`${shown ? "▾" : "▸"} ${name}`, toggle(key), "quiet")), ...(shown ? make() : [])));
}

/** `list`: oldest first. Its newest SHOWN, nothing new left out, "N more" over them, and `older`: how many only the Mac has. */
function newest(key, list, older) {
  const first = list.findIndex((x) => x.fresh), keep = Math.max(SHOWN, first < 0 ? 0 : list.length - first);
  const all = open.has(key) || list.length <= keep;
  return [older && all ? el("p", `${older} older: on the Mac`, "st more") : null,
    all ? null : put(el("div", undefined, "more"), link(`${list.length - keep} more`, toggle(key))), ...(all ? list : list.slice(-keep)).map((x) => x.node)];
}

/** One thing on the page: its words, when it was at the right, and what goes under. */
function entry(fresh, words, at, ...under) {
  const out = put(el("div", undefined, "entry"), put(el("div", undefined, "l"), words, el("span", fresh ? `new · ${when(at)}` : when(at), fresh ? "when new" : "when")),
    ...under);
  if (fresh) out.dataset.fresh = "1";
  return out;
}

function noteNode(n) {
  const key = `note:${n.id}`, shown = open.has(key);
  return fixed(key, [n, shown, shown && plans[n.id]], () => {
    const out = put(el("div", undefined, "entry"), link(`${shown ? "▾" : "▸"} Note: ${n.name}`, () => {
      if (!open.delete(key)) {
        open.add(key);
        delete plans[n.id]; // a note changes: read again at each opening
        fetchPlan(n.id);
      }
      draw();
    }));
    if (shown) out.append(plans[n.id] ? markdown(plans[n.id]) : el("p", plans[n.id] === null ? "Can't get it now. Press the name twice to try again." : "Loading…", "st"));
    return out;
  });
}

function topicView(t) {
  const page = t.page;
  if (was?.id !== t.id || page?.new) was = { id: t.id, since: page?.since };
  const since = was.since, fresh = (at) => Boolean(since && at && Date.parse(at) > Date.parse(since));
  const now = new Set(t.sessions.filter((s) => s.state === "works").map((s) => s.step));
  const allDone = t.steps.length > 0 && t.steps.every((s) => s.done);
  const strip = [];
  if (page && t.state !== "done") {
    if (allDone) strip.push(page.waits ? `All steps done. Waits for: ${page.waits}.` : "All steps done.");
    else {
      if (page.next) strip.push(`Next: ${page.next}.`.replace(/\.\.$/, "."));
      if (page.waits) strip.push(`Waits for: ${page.waits}.`.replace(/\.\.$/, "."));
    }
  }
  const answers = (page?.answers ?? []).map((a) => ({ ...a, fresh: fresh(a.at) }));
  const came = (page?.came ?? []).map((x) => ({ ...x, fresh: x.kind !== "you" && fresh(x.at) }));
  const talk = (page?.talk ?? []).map((x) => ({ ...x, fresh: fresh(x.reply_at) }));
  const count = [...answers, ...came, ...talk].filter((x) => x.fresh).length + (page?.asked ?? []).filter(fresh).length;
  const side = stepsDone(t);
  const head = fixed(`head:${t.id}`, [t.title, t.state, lineOf(t), side, t.description, t.about, strip, t.wait], () => put(el("div", undefined, "head"), el("h3", t.title),
    put(el("p"), el("b", STANDS[t.state], `mark ${t.state}`), lineOf(t) && lineOf(t) !== STANDS[t.state] ? `. ${lineOf(t)}` : ""),
    t.description || t.about ? el("p", t.description || t.about, t.description ? "" : "st") : null,
    ...strip.map((x) => el("p", x, "fact")), t.wait ? el("p", "Read this one on the Mac.", "fact") : null));
  const jump = count ? fixed(`new:${t.id}`, [count, when(since)], () => put(el("div", undefined, "more"),
    link(`${count} new since you looked, ${when(since)} ↓`, () => at("list").querySelector("[data-fresh]")?.scrollIntoView({ block: "center" })))) : null;

  const out = [head, jump, ...cardsBy(t.cards).map((c) => item(c, "card", true))];
  const made = tasks().filter((x) => (t.made ?? []).includes(x.id));
  if (t.steps.length || made.length) {
    const key = `steps:${t.id}`;
    out.push(fold(key, `Steps and tasks${side ? ` · ${side} done` : ""}`, () => [
      ...t.steps.map((s) => {
        const on = !s.done && now.has(s.n);
        return put(el("div", undefined, s.done ? "step d" : "step"), el("span", s.done ? "✓" : on ? "●" : "○", s.done || on ? "tick" : "st"), el("span", s.name, "t"),
          on ? el("span", "now", "st") : null);
      }),
      made.length ? el("h4", "For you to do") : null, ...made.map((x) => el("p", x.title, "made")),
    ], [t.steps, [...now], made.map((x) => x.title)]));
  }
  if (answers.length) {
    const key = `answers:${t.id}`, n = answers.length + (page.older_answers ?? 0), unseen = answers.filter((a) => a.fresh).length;
    const rows = answers.map((a) => ({ fresh: a.fresh, node: entry(a.fresh, el("b", a.text), a.at, a.about ? el("p", a.about.slice(0, 200), "st") : null) }));
    out.push(fold(key, `Your answers (${n})${unseen ? ` · ${unseen} new` : ""}`, () => newest(`all-answers:${t.id}`, rows, page.older_answers).filter(Boolean),
      [answers, open.has(`all-answers:${t.id}`), answers.map((a) => when(a.at))]));
  }
  const notes = t.notes ?? [];
  if (notes.length || came.length) out.push(sect(`came:${t.id}`, "What came out", 0), ...notes.map(noteNode));
  if (came.length) {
    const word = { step: "✓ Step done: ", you: "You: ", reply: "Reply: " };
    const rows = came.map((x) => ({ fresh: x.fresh, node: entry(x.fresh, linked(el("span"), `${word[x.kind] ?? ""}${x.text}`), x.at,
      x.left && !NOTHING_LEFT.test(x.left) ? el("p", `Left: ${x.left}`, "st") : null) }));
    out.push(fixed(`came-list:${t.id}`, [came, page.older_came, open.has(`all-came:${t.id}`), came.map((x) => when(x.at))],
      () => put(el("div"), ...newest(`all-came:${t.id}`, rows, page.older_came))));
  }
  const pressedHere = t.pressed ?? [], may = new Set(t.do ?? []), started = pressedHere.some((p) => p.do === "start" && going_(p));
  if (talk.length || pressedHere.length || may.size) out.push(sect(`talk:${t.id}`, "Write here", 0));
  if (talk.length) {
    out.push(fixed(`talk-list:${t.id}`, [talk, page.older_talk, talk.map((x) => when(x.at)), [...may], started], () => put(el("div"),
      page.older_talk ? el("p", `${page.older_talk} older: on the Mac`, "st more") : null, ...talk.map((x, i) => talkNode(x, may.has("say") ? () => act(t.id, "say", x.text) : null,
        x.needs && i === talk.length - 1 && may.has("start") && !started ? () => act(t.id, "start") : null)))));
  }
  out.push(...pressedHere.map(pressRow), ...topicBox(t));
  if (t.sessions.length) {
    out.push(sect(`ses:${t.id}`, "Who worked on it", 0), fixed(`ses:${t.id}`, [t.sessions, t.steps, open.has(`ses:${t.id}`)], () => put(sessions(`ses:${t.id}`, t.sessions, t.steps),
      el("p", "A session's window opens only on the Mac.", "st note"))));
  }
  return out.filter(Boolean);
}

/** What is open below the first level, with the way up: a card's own page, a topic, a line, or All projects. */
function inside() {
  const l = proj === ALL ? null : lineAt(proj), name = proj === ALL ? "All projects" : l?.name ?? "Projects";
  if (leaf) {
    const list = leaf.type === "card" ? data.cards : leaf.type === "fin" ? data.fin : data.msgs, x = list.find((y) => y.id === leaf.id);
    const to = proj === null ? (at("search").value.trim() ? "Search" : place === "msgs" ? "Messages" : "Projects") : topic ? topicOf(proj, topic)?.title ?? name : name;
    if (x) shown = x.id;
    return [bar(to), x ? node(x, leaf.type) : empty("That one is gone from the list.")];
  }
  const t = topic && topicOf(proj, topic);
  if (t) return [bar(name), ...topicView(t)];
  const top = wide.matches ? (news().length ? [bar("")] : []) : [bar("Projects")];
  return proj === ALL || !l ? [...top, ...allProjects()] : [...top, ...projectView(l)];
}

/** With two sides: the first level, and at the right what is open there; before anything is, the first card, else All projects. */
function sides() {
  if (proj !== null || leaf) return [firstLevel(proj), inside()];
  const card = data.cards.find((c) => c.id === first && !later(c)) ?? groups(needs().filter((c) => !c.waiting))[0]?.[2][0];
  if (!card || phoneViews.shape()) return [firstLevel(ALL), [...(news().length ? [bar("")] : []), ...allProjects()]];
  if (card.id !== first) [first, pickedAt] = [card.id, Date.now()]; // it stays, whatever comes to stand above it
  shown = card.id;
  return [firstLevel(ALL), [...unusedAnswers(), bar("All projects", () => level(ALL)), node(card, "card")]];
}

const msgs = () => (data.msgs.length ? [sect("msgs", "What was said", 0, sorter("msgs")), ...sorted("msgs", data.msgs).map((m) => item(m, "msgs"))] : [empty("Nothing was said in the last week.")]);

function results(q) {
  const hit = (...words) => words.flat().filter(Boolean).join(" ").toLowerCase().includes(q);
  for (const c of data.cards) if (c.plan && plans[c.id] === undefined) fetchPlan(c.id);
  const seen = data.cards.filter((c) => !c.private);
  const is = (c) => hit(c.title, c.text, c.project, c.summary, plans[c.id]);
  const named = (p) => p.project ?? "No project";
  const topicsFound = projects().flatMap((p) => p.topics.filter((t) => !t.private && hit(t.title, t.line)).map((t) => ({ p, t })));
  const groups = [
    ["Projects", lines().filter((l) => hit(l.name)), (l) => projectLine(l)],
    ["Topics", topicsFound, ({ p, t }) => fixed(`found:${t.id}`, [t.title, named(p), t.state], () => put(button(undefined, () => level(p.project ?? "", t.id), "row"),
      el("span", "●", `mark ${t.state}`), put(el("span", t.title, "t"), el("span", `${named(p)} · ${STANDS[t.state]}`, "sub"))))],
    ["Tasks", tasks().filter((t) => hit(t.title, lineName(t))), (t) => taskItem(t, false)],
    ["Questions", seen.filter((c) => c.kind !== "plan" && is(c)), (c) => item(c, "card")], ["Plans", seen.filter((c) => c.kind === "plan" && is(c)), (c) => item(c, "card")],
    ["Finished", data.fin.filter((f) => !f.private && hit(f.title, f.text, f.left, f.project)), (f) => item(f, "fin")],
    ["Messages", data.msgs.filter((m) => !m.private && hit(m.text, m.came, m.about, m.project)), (m) => item(m, "msgs")],
  ].filter(([, list]) => list.length);
  if (!groups.some(([name]) => name === kind)) kind = "";
  const chips = fixed("kinds", [kind, groups.map(([n, l]) => [n, l.length])], () => {
    const out = el("div", undefined, "btns");
    for (const [name, list] of [["", null], ...groups]) out.append(button(name ? `${name} ${list.length}` : "All", () => { kind = name; draw(); }, kind === name ? "on" : ""));
    return out;
  });
  if (!groups.length) return [empty(`Nothing with "${q}".`)];
  return [chips, ...groups.filter(([name]) => !kind || kind === name).flatMap(([name, list, make]) => [sect(`found:${name}`, name, list.length), ...(name === "Tasks" ? capped("found", list, make) : list.map(make))])];
}

async function fetchPlan(id) {
  if (fetchPlan.going.has(id)) return;
  fetchPlan.going.add(id);
  try {
    const r = await fetch(`/plan/${encodeURIComponent(id)}`, { signal: AbortSignal.timeout(LIMIT) });
    plans[id] = r.ok ? (await r.json()).plan : null;
  } catch {
    plans[id] = null;
  }
  fetchPlan.going.delete(id);
  draw();
}
fetchPlan.going = new Set();

/** Puts these in one side of the page. What is there already and hasn't changed stays the same element, and the one being typed in isn't
 *  moved, so a list that comes in costs no typed word and no place. */
function show(side, items) {
  const list = at(side), active = document.activeElement, next = new Map();
  const nodes = items.map(({ key, sig, make }) => {
    const old = drawn[side]?.get(key), node = old && old.sig === sig ? old.node : make();
    next.set(key, { sig, node });
    return node;
  });
  drawn[side] = next;
  const keep = new Set(nodes);
  for (const child of [...list.children]) if (!keep.has(child)) child.remove();
  const held = nodes.findIndex((n) => n.contains(active));
  nodes.forEach((node, i) => {
    if (i === held) return;
    if (held >= 0 && i < held) { list.insertBefore(node, nodes[held]); return; } // in order, each right before the one that stays
    const where = i ? nodes[i - 1].nextSibling : list.firstChild;
    if (where !== node) list.insertBefore(node, where);
  });
}

function age() {
  const shut = data.machines.filter(away);
  at("age").className = shut.length ? "shut" : "";
  const says = data.machines.map((m) => {
    const from = !m.at ? `Never heard from ${the(m.name)}.` : away(m) ? `No word from ${the(m.name)} since ${when(m.at)}: shut or offline. This list is from then.` : `From ${the(m.name)}, ${ago(m.at)}`;
    return from + (m.saved ? ` · ${m.saved} answer${m.saved > 1 ? "s" : ""} saved, not picked up yet` : "");
  });
  const got = data.tasks;
  if (got?.failed) says.push(got.at ? `Can't read your tasks now: they are from ${ago(new Date(got.at * 1000).toISOString())}.` : "Can't read your tasks, so they aren't in the number.");
  else if (got && !got.at) says.push("Reading your tasks…");
  if (got?.failed) at("age").className = "shut";
  at("age").textContent = says.join(" · ");
}

/** The two words, and on Messages the chat and its box. Needs nothing from /waiting. */
function frame() {
  const q = at("search").value.trim(), messages = place === "msgs" && !q && !leaf;
  at("find").hidden = Boolean(leaf); // a card's own page has the way back and nothing above to type in
  at("chat").hidden = at("adding").hidden = !messages;
  drawChat();
  const words = at("words"), n = data ? number() : 0, asks = (talk?.sent ?? []).filter((m) => m.state === "asks").length;
  const sig = JSON.stringify([place, n, asks, Boolean(q)]);
  if (words.dataset.sig === sig) return;
  words.dataset.sig = sig;
  const word = (id, name, number) => put(button(name, () => {
    place = id;
    level(null); // also to Messages: Back would go up a level that doesn't show there
  }, place === id && !q ? "on" : ""), count(number));
  words.replaceChildren(word("turn", "Projects", n), word("msgs", "Messages", asks));
}

function draw() {
  if (data) phoneViews.fresh(data);
  frame();
  if (!data) return;
  age();
  const q = at("search").value.trim().toLowerCase();
  // what is gone is left: a topic or a line of the list. A card's own page stays and says so, so nothing moves under a finger.
  if (!leaf && !rising) {
    const had = [proj, topic];
    if (topic && !topicOf(proj, topic)) topic = null;
    if (proj !== null && proj !== ALL && !lineAt(proj)) [proj, topic] = [null, null];
    if ((had[0] !== proj || had[1] !== topic) && history.state?.depth) rewind(levels(proj, topic, null), history.state.depth); // or Back goes up to what is gone
  }
  const split = wide.matches && place === "turn" && !q;
  document.body.classList.toggle("wide", split);
  shown = null;
  const [items, side] = split ? sides() : [leaf ? inside() : q ? results(q) : place === "msgs" ? msgs() : proj !== null ? inside() : [...(news().length ? [bar("")] : []), ...firstLevel(null)], []];
  if (gone) {
    items.unshift(fixed(`gone:${gone.id}`, gone, () => put(el("div", undefined, "card"), el("p", "That card was closed meanwhile. What you had typed:"), el("p", gone.words, "words"),
      link("Forget it", () => { gone = null; draw(); }))));
  }
  const active = document.activeElement, field = active?.dataset?.k, caret = field ? [active.selectionStart, active.selectionEnd] : null;
  show("left", items);
  show("side", side);
  const opened = !q && !leaf && topic && place === "turn" ? topicOf(proj, topic) : null;
  if (opened) markSeen(opened);
  if (!topic) was = null; // left: the next opening counts from the look that was just made. A card of it, opened and closed, keeps the marks
  if (field && document.activeElement?.dataset?.k !== field) {
    const again = at("list").querySelector(`[data-k="${CSS.escape(field)}"]`);
    if (again) { again.focus({ preventScroll: true }); again.setSelectionRange(...caret); }
  }
}

/** The open card left the list while there were words in its box: they stay on the page. */
function keepTyped(now) {
  if (!data || !shown || !data.cards.some((c) => c.id === shown) || now.cards.some((c) => c.id === shown)) return;
  const words = Object.entries(drafts).filter(([k, v]) => k.includes(shown) && v.trim()).map(([, v]) => v).join("\n");
  if (words) gone = { id: shown, words };
}

// A card's link is this address with the card's name after `#`. Which card that is can't be told here, as the Mac's names are changed on the way, but
// the name starts with its project: All projects opens with that project's cards all shown. The name is only compared, never drawn.
let followed = history.state ? "" : location.hash.slice(1); // a page that is at a level already stays there
function follow() {
  let project = "";
  try { project = decodeURIComponent(followed).split(":")[0]; } catch {} // a broken `%`
  followed = "";
  if (!project || place !== "turn" || !needs().some((c) => c.project === project)) return;
  open.add(`group:${project}`);
  phoneViews.clear();
  level(ALL);
}

async function load() {
  if (busy) return;
  const before = sends;
  try {
    const r = await fetch("/waiting", { signal: AbortSignal.timeout(LIMIT) });
    if (!r.ok) throw new Error();
    const now = await r.json();
    if (sends !== before) return; // a press went out meanwhile; this list is from before it
    keepTyped(now);
    data = now;
    for (const [id, p] of presses) if (p.ok && p.ok <= before) presses.delete(id); // done, and this list has it
    if (followed) follow();
    draw();
    // the tasks are being read, and there are none yet or they are old: look again soon rather than in twenty seconds
    const got = data.tasks;
    if (got?.reading && !again && Date.now() / 1000 - (got.at ?? 0) > 120) again = setTimeout(() => { again = null; load(); }, 2000);
  } catch {
    if (!busy) {
      draw(); // a night may have passed: what is due by now is told from the old list too
      at("age").className = "shut";
      at("age").textContent = "Can't reach it now. Is Tailscale on? What is shown may be old.";
    }
  }
}

at("search").oninput = () => { kind = ""; first = null; draw(); };
// folded while words were being typed in the card that opened by itself: it keeps the screen, on a page of its own
wide.addEventListener("change", () => {
  const typing = !wide.matches && place === "turn" && proj === null && !leaf && shown && Object.entries(drafts).some(([k, v]) => k.includes(shown) && v.trim());
  if (typing) level(ALL, null, { id: shown, type: "card" });
  else draw();
});
const refresh = () => { if (!document.hidden) { load(); loadTalk(); } };
document.addEventListener("visibilitychange", refresh);
setInterval(refresh, 20000);
setInterval(() => { if (!document.hidden && underWay()) load(); }, 5000); // a reply shows within seconds
frame();
load();
loadTalk();
