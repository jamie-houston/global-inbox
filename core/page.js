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
const { doneOf } = viewRules; // of a topic that is done: is it signed off, since when, and what came out
const WHY_THERE = {
  old: "it was pressed before the phone was last switched on, or the topic is gone", private: "it names something private, so do it on the Mac", empty: "there were no words",
  moved: "the topic had changed by then. Look again", name: "a topic can't be made with that name. There may be one already", open: "a card of it is still open, or its session is working",
  full: "there is no room for it now", broke: "the Mac stopped halfway, so it may have started. Look there first", late: "the day it was put off to had passed", note: "the Mac can't show that plan here, so read it there", failed: "it went wrong on the Mac",
};
const notUsed = (p) => `Not used: ${p.do === "order" && p.why === "moved" ? "the order had changed by then. Look again" : p.do === "box-on" && p.why === "moved" ? "that task isn't open any more" : (p.do in PRESSED ? WHY_THERE : WHY)[p.why] ?? p.why}.`;
const SORTS = ["Newest first", "Oldest first", "By project"];
const STANDS = { needs: "Needs you", stopped: "With the desk", works: "Working now", planned: "Planned", blocked: "Waiting", idea: "No plan yet", done: "Done" }; // as core/topics.py has them
const SESSION = { works: "works", waits: "waits for you", idle: "is idle", ended: "ended", paused: "paused" };
const wide = matchMedia("(min-width: 700px)"); // a wide screen: the lists at the left, what was picked at the right
const open = new Set(), drafts = {}, marks = {}, picks = {}, plans = {}, sort = { fin: 0, msgs: 0 }, drawn = {}, tops = [];
let data = null, place = "turn", pickedAt = 0, movedAt = 0, kind = "", gone = null, busy = false, sends = 0, quiet = null;
// Where in Projects: the open line (its key, ALL for "All projects", null for the list of them), the topic (its id) and the card,
// report or message that has a page of its own ({id, type}). The page's history holds them too, for the Back button: a level each.
const ALL = 0; // no line's key is a number
let proj = history.state?.proj ?? null, topic = history.state?.topic ?? null, leaf = history.state?.card ?? null, over = history.state?.over ?? null, wanted = null, rising = false;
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
const toggle = (key) => () => { if (!open.delete(key)) open.add(key); keepFolds(); draw(); };

// Which groups are unfolded outlasts a reload, as the pressed view does; what is open in a card or a task doesn't
const FOLDS = "gi-folds", IS_FOLD = /^(state|tasks|due|page):|^(due|rest|missed|signed|fin|pressed|off|answers)$/;
try { for (const key of JSON.parse(localStorage.getItem(FOLDS)) ?? []) if (IS_FOLD.test(key)) open.add(key); } catch {} // nothing kept, or nothing that reads: all is folded
function keepFolds() {
  try { localStorage.setItem(FOLDS, JSON.stringify([...open].filter((key) => IS_FOLD.test(key)))); } catch {} // full or forbidden: then a reload folds everything
}

function when(iso) {
  if (!iso) return ""; // of a private task only that it is there
  const d = new Date(iso), days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(iso).setHours(0, 0, 0, 0)) / 86400000);
  return days < 1 ? d.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" }) : days === 1 ? "Yesterday"
    : d.toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

/** When a thing was asked, on its card: date and time. */
function stamp(iso) {
  const d = new Date(iso);
  return iso ? `${d.toLocaleDateString("en-US", { month: "short", day: "numeric" })}, ${d.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" })}` : "";
}

function ago(iso) {
  const s = Math.max(0, Math.round((Date.now() - Date.parse(iso)) / 1000));
  return s < 120 ? `${s} seconds ago` : s < 7200 ? `${Math.round(s / 60)} min ago` : s < 172800 ? `${Math.round(s / 3600)} hours ago` : `${Math.round(s / 86400)} days ago`;
}

const the = (machine) => `the ${machine.charAt(0).toUpperCase()}${machine.slice(1)}`;
const away = (m) => !m.at || Date.now() - Date.parse(m.at) > 180000; // it says something every minute while it is awake
const waits = () => (LOCAL ? LOCAL.saved : data.machines.some(away) ? "Saved. The Mac is shut or offline; it goes in when it is back." : "Saved. The Mac takes it within a minute.");

function say(text, bad = false) {
  const e = at("said");
  e.textContent = text;
  e.className = bad ? "bad" : "";
  clearTimeout(quiet);
  if (text && text !== "Sending…") quiet = setTimeout(() => say(""), bad ? 12000 : 4000);
}

/** What was said of the last press goes with the page it was on, and once the Mac has what it was about. */
const quieted = () => { if (at("said").textContent !== "Sending…") say(""); };
const waiting = () => signs.size > 0 || [...data.pressed, ...projects().flatMap((p) => [...(p.pressed ?? []), ...p.topics.flatMap((t) => t.pressed ?? [])]), ...(data.boxes ?? []).flatMap((b) => b.pressed ?? []), ...(data.ask?.pressed ?? []), ...data.fin.flatMap((f) => f.pressed ?? [])].some((p) => p.state === "waiting");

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
function linked(parent, words, between = (bit) => [bit]) {
  String(words).split(ADDRESS).forEach((bit, i) => {
    if (!(i % 2)) return parent.append(...between(bit));
    let cut = bit;
    while (".,;:!?'’‘…*~]}".includes(cut.at(-1)) || (cut.endsWith(")") && cut.split("(").length < cut.split(")").length)) cut = cut.slice(0, -1);
    parent.append(address(cut), bit.slice(cut.length));
  });
  return parent;
}

const topLine = (l) => [l?.mark, l?.text].filter(Boolean).join(" ");

/** A block between ``` marks: to be pasted elsewhere, so it has the one Copy button. */
function copyBlock(text) {
  const copy = button("Copy", () => navigator.clipboard.writeText(text).then(() => { copy.textContent = "Copied"; }, () => { copy.textContent = "Can't copy here"; }), "link");
  return put(el("div", undefined, "copy"), el("pre", text), copy);
}
/** `words` with each such block as one, and the rest drawn by `draw`. */
const copiable = (words, draw) => planRules.blocks(words).map((b) => (b.code ? copyBlock(b.text) : draw(b.text)));

/** A card's words: the first line as its heading, then the rest. */
function cardWords(text) {
  return planRules.blocks(text).flatMap((b, i) => {
    if (b.code) return [copyBlock(b.text)];
    const lines = planRules.cardLines(b.text), head = i ? [] : [inline(el("h3"), topLine(lines.shift()))];
    return lines.length ? [...head, laid(lines)] : head;
  });
}

// A topic's issues and pull requests: their ids, and the address that one of GitHub's says by itself (`address` in core/on_topics.py). How
// another source's are is known on the Mac alone, so such a one is named by its id, as is each from an older Mac.
const REF_SHOWN = 80; // of an address or an id, the most that shows

const shortRef = (words) => (words.length > REF_SHOWN ? `${words.slice(0, REF_SHOWN - 1)}…` : words);

function hung({ ref, url }) {
  const a = address(url ?? "");
  if (!a.href) return el("p", shortRef(ref), "fact");
  a.textContent = shortRef(a.textContent);
  return put(el("p", undefined, "fact"), a);
}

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

// --- one card after another: the row, and the wait an answer has for Undo ------------------------------------

const hold = { ms: viewRules.row.MS, deaf: 700 }; // how long an answer can be taken back; and how long a card that came by itself takes no tap
const held = []; // what was pressed on a card and hasn't had the server's yes or no, in the order pressed
let queue = Promise.resolve(), deaf = 0, deafAll = false, presses_ = 0; // deafAll: the list too, and not only a card
let lostPress = null; // the last one that wasn't saved: {id, name, why}
const notSaved = new Map(); // the cards whose press wasn't saved -> that press: open again, also in a row
let self = null, auto = false; // on a wide screen: the row of the card that opened by itself, and whether that one is on the page

function isHeld(id) { return held.some((h) => h.card.id === id && h.what !== "back"); }
/** The cards, less those just pressed: they are out of the lists and the number until Undo. */
const unheld = () => data.cards.filter((c) => !isHeld(c.id));
const rowable = (c) => !c.private && !c.waiting && !later(c);

/** `keys`: the typed words this press used up. They, the marks and the picks are kept until the server's yes. */
function send(card, words, what = "answer", keys = []) {
  if (Date.now() - pickedAt < 500) return; // the second half of the tap that opened the card was not meant for a button on it
  const mine = held.filter((h) => h.card.id === card.id);
  if (mine.some((h) => h.what === what && h.words === words)) return; // pressed twice
  if (what !== "discuss" && mine.some((h) => h.what === "answer")) return say("It is answered already, and on its way.", true);
  release(); // the one before goes now
  const h = { n: ++presses_, ...(LOCAL && { press: pressName() }), card, words, what, keys, typed: keys.map((k) => drafts[k]), name: cardName(card), row: rowNow()?.row ?? null,
    from: { proj, topic, leaf: leaf && structuredClone(leaf) } };
  held.push(h);
  if (lostPress?.id === card.id) lostPress = null; // of another card it stays, or a quick next answer would hide it
  notSaved.delete(card.id);
  if (what === "snooze") open.delete(`snooze:${card.id}`);
  if (what === "back") return void post(h); // nothing to take back
  h.timer = setTimeout(() => post(h), hold.ms);
  onwards(card, what);
  draw();
}

/** In line behind what was pressed before it, so none is dropped. */
function post(h) {
  if (h.sent) return;
  clearTimeout(h.timer);
  h.sent = true;
  queue = queue.then(() => deliver(h));
  draw();
}
const release = () => held.forEach(post);

/** Once for each press. Also straight from `leaving`, past the line: a page that goes has no time to wait. */
function deliver(h) {
  return (h.done ??= (async () => {
    clearTimeout(h.timer);
    h.sent = true;
    sends++; // a list asked for before this is from before it
    say("Sending…");
    let why = null;
    try {
      const r = await fetch("/answer", { method: "POST", headers: { "Content-Type": "application/json", "X-Gi-Page": "answer" }, keepalive: true,
        body: JSON.stringify({ id: h.card.id, words: h.words, do: h.what, ...(LOCAL && { press: h.press }) }), signal: AbortSignal.timeout(LIMIT) });
      const reply = await r.json();
      if (!reply.ok) why = reply.text;
    } catch {
      why = "No reply, so it may not be saved. If the card is still here, answer again.";
    }
    held.splice(held.indexOf(h), 1);
    sends++;
    const id = h.card.id, card = data.cards.find((c) => c.id === id);
    if (why) {
      lostPress = { id, name: h.name, why };
      notSaved.set(id, h);
      say(`${why} Card: ${nameNow(id, h.name)}`, true);
    } else {
      if (h.what === "answer" && h.typed.some(Boolean)) sentOff.push(h);
      wordsUsed(h);
      if (h.what === "answer") delete marks[id], delete picks[id], (data.cards = data.cards.filter((c) => c.id !== id));
      if (h.what === "snooze" && card) card.until = Date.now() / 1000 + 3600; // under "Put off" at once; the next list has its real end
      if (h.what === "back" && card) card.until = 0; // and again among what needs the person
      say(waits());
    }
    draw();
    await load();
    if (notSaved.has(id) && h.keys.length && !data.cards.some((c) => c.id === id)) { gone = { id, words: h.words }; draw(); } // the card is gone: the words stay in sight
  })());
}

const sentOff = []; // presses the server has whose typed words are gone from the page: the Mac may still not take one
const wordsUsed = (h) => h.keys.forEach((k, i) => { if (drafts[k] === h.typed[i]) delete drafts[k]; }); // more was typed meanwhile: that stays
/** A new list that has a press after all: only the reply to it was lost. */
function arrived(now) {
  for (const [id, h] of notSaved) if (now.pressed.some((p) => p.card === id && p.do === h.what && p.text === h.words && p.state !== "unused")) {
    notSaved.delete(id);
    wordsUsed(h);
    if (lostPress?.id !== id) continue;
    lostPress = null;
    say(waits());
  }
}

/** The card that a plan's card was made into when its note changed, or none. */
const madeAgain = (cards, id, first = id) => cards.find((c) => c.first && c.id !== id && (c.first === first || c.first === id));
/** A plan's card that was made again has another id. What was typed on the old one, or sent from here and not taken as the plan had changed, goes into the
 *  new one's own box: its parts may be others now, so no words, marks or picks go to a part. */
function carryTyped(now) {
  const move = (id, first, words) => {
    const next = words.length && madeAgain(now.cards, id, first);
    if (next) drafts[`w:${next.id}`] = [drafts[`w:${next.id}`], ...words].filter((w) => w?.trim()).join("\n");
    return next;
  };
  const there = new Set(now.cards.map((c) => c.id)), typed = {};
  for (const [k, v] of Object.entries(drafts)) {
    const id = /^w:/.test(k) ? k.slice(2) : /^v:/.test(k) ? k.slice(2, k.lastIndexOf(":")) : null;
    if (id && !there.has(id) && v.trim()) (typed[id] ??= []).push(v);
  }
  for (const [id, words] of Object.entries(typed)) if (move(id, data?.cards.find((c) => c.id === id)?.first, words)) for (const k of Object.keys(drafts)) if (k === `w:${id}` || k.startsWith(`v:${id}:`)) delete drafts[k];
  for (const h of [...sentOff]) {
    if (!now.pressed.some((p) => p.card === h.card.id && p.do === h.what && p.text === h.words && p.state === "unused" && p.why === "changed")) continue;
    if (move(h.card.id, h.card.first, h.typed.filter(Boolean))) sentOff.splice(sentOff.indexOf(h), 1);
  }
}

function takeBack(h) {
  clearTimeout(h.timer);
  held.splice(held.indexOf(h), 1);
  const id = h.card.id, here = rowNow();
  if (h.keys.length && !data.cards.some((c) => c.id === id)) gone = { id, words: h.words }; // closed meanwhile: the words stay in sight
  if (h.row) delete h.row.done[id];
  if (here?.row.ids.includes(id)) { delete here.row.done[id]; return goTo(id); }
  if (leaf?.id !== id && h.from.leaf?.id === id) { // back to the card, where it was answered
    if (h.from.leaf.row) delete h.from.leaf.row.done[id];
    return level(h.from.proj, h.from.topic, h.from.leaf, true);
  }
  if (!leaf && self) { delete self.done[id]; first = id; }
  draw();
}

/** A card that turned private since isn't named any more. */
const nameNow = (id, name) => (data.cards.find((c) => c.id === id)?.private ? "A private card" : name);
const untilWord = (w) => SNOOZES.find(([v]) => v === w)?.[1];
/** What can still be taken back, else what wasn't saved. */
function strip() {
  const out = el("div", undefined, "held"), h = held.findLast((x) => !x.sent && x.what !== "back");
  if (h) return put(out, el("span", `${viewRules.row.said(h.what, h.what === "snooze" ? untilWord(h.words) : headline(h.words))} · ${nameNow(h.card.id, h.name)}`), button("Undo", () => takeBack(h)));
  if (!lostPress) return out;
  const { id, name, why } = lostPress, there = data.cards.some((c) => c.id === id);
  out.className = "held bad";
  return put(out, el("span", viewRules.row.lost(nameNow(id, name), why)), there ? button("Open", () => openAgain(id)) : null);
}
const stripSig = () => [held.findLast((x) => !x.sent && x.what !== "back")?.n, lostPress, ...held.map((h) => nameNow(h.card.id, h.n)), lostPress && data.cards.some((c) => c.id === lostPress.id), lostPress && nameNow(lostPress.id, "")];

function openAgain(id) {
  lostPress = null;
  if (rowNow()?.row.ids.includes(id)) return goTo(id);
  level(ALL, null, { id, type: "card" });
}

// The row: `row` in core/view.js, which the Mac draws from too. It is part of the
// card's level in the page's history, so Back is one step to the list, and a reload or a topic's link comes back to the same card.

/** A project's own cards, as its page shows them. */
const lineCards = (l) => {
  const p = projects().find((x) => !l.area && (x.project ?? "") === lineKey(l));
  return urgent(cardsBy([...new Set([...l.ids, ...(p?.cards ?? []).map((c) => c.id)])]).filter((c) => !later(c) && !c.waiting));
};

/** The ids of a list's cards, in its order, those behind "N more" too. */
function scopeOf(from) {
  let list = [];
  if (from.at === "all") list = groups(needs().filter((c) => !c.waiting)).flatMap((g) => g[1]);
  if (from.at === "line" && lineAt(from.key)) list = lineCards(lineAt(from.key));
  if (from.at === "topic") list = cardsBy(topicOf(from.key, from.id)?.cards ?? []);
  if (from.at === "view") {
    const v = phoneViews.shape(), got = v && JSON.stringify(v) === from.view && phoneViews.worked(v, data);
    if (got) list = viewRules.arrange(v, got.found, got.today).flatMap((g) => g.things).filter((x) => x.type === "card").map((x) => x.raw);
  }
  return [...new Set(list.filter(rowable).map((c) => c.id))];
}

/** A tap on a card in a list: the row goes on from it, and those above it come last. One card alone has none. */
function openCard(key, on, id) {
  const view = phoneViews.shape();
  const from = on ? { at: "topic", key, id: on } : key !== ALL ? { at: "line", key } : view ? { at: "view", view: JSON.stringify(view) } : { at: "all" };
  level(key, on, { id, type: "card", ...rowFrom(from, id) });
}
function rowFrom(from, id) {
  const row = viewRules.row.of(from, scopeOf(from), id);
  return row ? { row } : {};
}

const rowNow = () => (leaf ? (leaf.row ? { row: leaf.row, cur: leaf.id } : null) : auto && self ? { row: self, cur: first } : null);
const keepRow = () => { if (leaf?.row && history.state?.card) history.replaceState({ ...history.state, card: leaf }, ""); };

const knows = { held: isHeld, card: (id) => data.cards.find((c) => c.id === id), open: rowable, off: (c) => later(c), lost: (id) => notSaved.has(id) };
const standing = (row, id) => viewRules.row.standing(row, id, knows);

/** A new list: the open one stays, to say what became of it. */
function catchUp(row, cur) {
  if (viewRules.row.catchUp(row, cur, scopeOf(row.from), knows)) keepRow();
}

function goTo(id) {
  if (leaf) { leaf = { ...leaf, id }; keepRow(); } else first = id;
  [deaf, deafAll] = [Date.now() + hold.deaf, false];
  draw();
  if (!wide.matches) scrollTo(0, 0);
  at("side").scrollTop = 0;
}

const goOn = (row, cur) => goTo(viewRules.row.next(row, cur, knows));

function onwards(card, what) {
  const r = rowNow();
  if (r?.cur === card.id) {
    viewRules.row.did(r.row, card.id, what);
    goOn(r.row, card.id);
  } else if (leaf?.id === card.id && what !== "discuss") { // alone: back to where it was opened from
    [deaf, deafAll] = [Date.now() + hold.deaf, true];
    up();
  }
}

function skip() {
  const { row, cur } = rowNow();
  viewRules.row.skip(row, cur);
  goOn(row, cur);
}

function rowBar({ row, cur }, leave, words) {
  const rules = viewRules.row, back = rules.previous(row, cur, knows), n = row.ids.indexOf(cur) + 1;
  return fixed("rowbar", [cur, n, row.ids.length, back, stripSig()], () => {
    const previous = link(rules.PREVIOUS, () => { row.skipped = row.skipped.filter((id) => id !== back); goTo(back); }, "turn");
    previous.disabled = !back;
    return put(el("div", undefined, "rowbar"), put(el("div", undefined, "line"), link(`‹ ${words}`, leave), el("span", rules.place(row, cur), "st nth"),
      previous, cur === "end" ? null : link(rules.SKIP, skip, "turn")), strip());
  });
}

const s_ = (n, one) => `${n} ${one}${n === 1 ? "" : "s"}`;

function rowEnd(row, leave) {
  const { left, counts, head, again } = viewRules.row.ended(row, knows);
  const names = left.map((id) => cardName(data.cards.find((c) => c.id === id)));
  const hidden = data.cards.filter((c) => c.private && !later(c)).length, due = forMe().filter((t) => !t.step && !t.request).length;
  const notes = [hidden && `${s_(hidden, "private card")}: answer on the Mac.`, due && `${s_(due, "task")} due, on the list.`,
    data.machines.some(away) && "The Mac is asleep: your answers wait for it."].filter(Boolean);
  return fixed("end", [counts, names, notes], () => put(el("div", undefined, "card"), el("h3", head),
    names.length ? put(el("ul"), ...names.map((name) => el("li", name))) : null, ...notes.map((words) => el("p", words, "st")),
    put(el("div", undefined, "btns"), left.length ? button(again, () => { row.skipped = []; goTo(left[0]); }, "main") : null,
      button(viewRules.row.LEAVE, leave))));
}

/** The card of a row, or its end, under the row's bar. */
/** `words`: what the way out of the row is called. */
function rowNodes(r, leave, words = "List") {
  const { row, cur } = r;
  catchUp(row, cur);
  if (cur === "end") return [rowBar(r, leave, words), rowEnd(row, leave)];
  const x = data.cards.find((c) => c.id === cur);
  if (x && !isHeld(cur)) {
    shown = cur;
    return [rowBar(r, leave, words), node(x, "card")];
  }
  return [rowBar(r, leave, words), empty(x ? viewRules.row.HELD : viewRules.row.GONE),
    fixed(`next:${cur}`, "", () => put(el("div", undefined, "btns"), button(viewRules.row.NEXT, () => goOn(row, cur), "main")))];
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
  t.oninput = () => { drafts[key] = t.value; keepPlans(); if (watch) watch(); };
  return t;
}

// What is marked, picked and typed on a plan stays on the phone, through a reload too, until it is sent or its card is gone.
const PLANS_KEPT = "gi-plans";
try {
  const kept = JSON.parse(localStorage.getItem(PLANS_KEPT)) ?? {};
  Object.assign(marks, kept.marks);
  Object.assign(picks, kept.picks);
  Object.assign(drafts, kept.notes);
} catch {} // nothing kept, or nothing that reads
function keepPlans() {
  const notes = Object.fromEntries(Object.entries(drafts).filter(([k, v]) => v && /^[vw]:/.test(k)));
  try { localStorage.setItem(PLANS_KEPT, JSON.stringify({ marks, picks, notes })); } catch {} // full or forbidden: then a reload loses it
}
/** Of cards that aren't in the list any more, nothing is kept. */
function dropPlans() {
  const there = new Set(data.cards.flatMap((c) => [c.id, c.heard]));
  for (const kept of [marks, picks]) for (const id of Object.keys(kept)) if (!there.has(id)) delete kept[id];
  for (const key of Object.keys(drafts)) if (/^[vw]:/.test(key) && !there.has(key.slice(2, key[0] === "v" ? key.lastIndexOf(":") : undefined))) delete drafts[key];
}

/** A box and its button, which waits for words. */
function wordsRow(key, hint, label, press, main) {
  const made = button(label, () => press((drafts[key] ?? "").trim()), main ? "main" : "");
  const check = () => { made.disabled = !(drafts[key] ?? "").trim(); };
  const out = put(el("div", undefined, "send"), box(key, hint, check), made);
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

const boxThere = () => Boolean(data?.ask); // a Mac wrote the box's line: the box on top asks there (core/feed.py). Without it, it sends to the agent as before
let boxAs = null;

function taskBox() {
  const ask = boxThere();
  if (ask !== boxAs) {
    boxAs = ask;
    at("ask").hidden = !ask;
    at("add").textContent = ask ? "Add as a task" : "Send";
    at("add").className = ask ? "" : "main";
    at("task").placeholder = ask ? "Ask anything" : "Message agent";
    at("task").setAttribute("aria-label", at("task").placeholder);
  }
  at("ask").disabled = busy || going || !task.words.trim();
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
    const r = await fetch("/add", { method: "POST", headers: { "Content-Type": "application/json", "X-Gi-Page": "answer" }, body: JSON.stringify(boxThere() ? { ...task, as: "task" } : task), signal: AbortSignal.timeout(LIMIT) });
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

/** Ask: the words go to the Mac as a press, and wait there if it sleeps. */
async function askThere() {
  const words = task.words.trim();
  if (going || !words) return;
  going = true;
  taskBox();
  tell("");
  if (await act(data.ask.id, "box", words) && task.words.trim() === words) {
    Object.assign(task, { words: "", id: null });
    localStorage.removeItem("gi-task");
    at("task").value = "";
  }
  going = false;
  taskBox();
}

at("add").onclick = addTask;
at("ask").onclick = askThere;
at("task").onkeydown = (e) => {
  if (e.key !== "Enter" || e.shiftKey || e.isComposing) return;
  e.preventDefault();
  (boxThere() ? askThere : addTask)();
};
taskBox();

const readList = deltaRules.reader((url, how) => fetch(url, how)); // of a list it asked for before, only what changed is sent
/** The chat is drawn from /sent alone: it shows with no list from /waiting. */
async function loadTalk() {
  if (LOCAL) return;
  const n = ++asked;
  try {
    const now = await readList("/sent", AbortSignal.timeout(LIMIT));
    if (!now || n !== asked) return; // a later one is on its way
    talk = now;
    frame();
  } catch {} // what is shown stays
}

function pair(m) {
  const reply = put(el("div", undefined, m.state === "asks" ? "reply asks" : "reply"), ...copiable(m.reply, (t) => el("p", t)));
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
  return put(el("div", undefined, "by"), el("b", project), c.from ? el("span", c.from) : null, c.at ? el("span", stamp(c.at)) : null, c.private ? el("span", "private") : null);
}

const projectOf = (c) => c.project || (c.private ? "Private" : "No project");
const headline = (text) => String(text).split("\n").find((l) => l.trim())?.trim() ?? "";
const afterHeadline = (text) => String(text).split("\n").slice(String(text).split("\n").findIndex((l) => l.trim()) + 1).join("\n").trim();

const saidBy = (who, words) => linked(put(el("p", undefined, "words"), el("b", who)), words);

// --- a talk looks like a chat (core/talks.py): yours right, replies left ---
/** `who`: "You" for the person's own words, which stand right. `at`: already in words, or "". */
function bubble(who, words, at = "") {
  const mine = who === "You";
  return put(el("div", undefined, mine ? "say" : "reply"), el("span", [who, at].filter(Boolean).join(" · "), "st who"), ...copiable(words, (t) => linked(el("p"), t, named)));
}

// --- a topic, plan or card named in a message is a link to it (`viewRules.namesIn`, as on the Mac) ---
const namesOf = new WeakMap(); // by what was read
function linkable() {
  if (!data) return [];
  if (!namesOf.has(data)) namesOf.set(data, viewRules.linkNames(
    projects().filter((p) => p.project !== "Private").flatMap((p) => p.topics.map((t) => ({ title: t.title, name: t.name, private: t.private || t.title === "A private topic", to: ["topic", t.id] }))),
    data.cards.map((c) => ({ title: c.title, short: c.short, private: c.private, to: ["card", c.id] }))));
  return namesOf.get(data);
}

/** A message's words, the names in them pressable; the page that is open has no link to itself. */
function named(words) {
  return viewRules.namesIn(words, linkable()).map(([bit, to]) => {
    if (!to || to[1] === (to[0] === "topic" ? topic : leaf?.id)) return bit;
    const a = el("a", bit, "web");
    a.href = "#";
    a.leads = () => linkable().some(([name, x]) => name === bit.toLowerCase() && x[0] === to[0] && x[1] === to[1]);
    a.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (!a.leads()) return;
      if (to[0] === "topic") toTopic(to[1], leaf ?? { type: "list" }); // over it: from Messages too, the topic is what shows
      else level(ALL, null, { id: to[1], type: "card" });
    });
    return a;
  });
}

/** Under the person's last words: that the reply comes here, or that none does and the way to ask again. */
const awaited = (list, again) => { const words = LOCAL ? "" : viewRules.awaits(list); return !words ? [] : "none" in list.at(-1) ? [el("p", words, "st"), link("Send again", again)] : [el("p", words, "st")]; };

function thread(card) {
  const sent = [...data.pressed.filter((p) => p.card === card.id && p.do === "discuss" && p.state !== "taken"),
    ...held.filter((h) => h.card.id === card.id && h.what === "discuss").map((h) => ({ text: h.words, state: "held" }))];
  if (!card.thread.length && !sent.length) return null;
  const out = el("div");
  for (const m of card.thread) out.append(bubble(m.you ? "You" : "Reply", m.text));
  if (!sent.length) out.append(...awaited(card.thread, () => send(card, card.thread.at(-1).text, "discuss")));
  for (const p of sent) {
    out.append(bubble("You", p.text || "(no words)"),
      p.state === "held" ? el("p", "Not sent yet.", "st") : p.state === "waiting" ? el("p", waits(), "st wait") : el("p", `Not used: ${WHY[p.why] ?? p.why}.`, "st no"));
  }
  return out;
}

const SNOOZES = [["hour", "1 hour"], ["day", "Tomorrow"], ["week", "1 week"], ["month", "1 month"]]; // as the Mac's buttons
const choicesRow = (list, press, now) => put(el("div", undefined, "btns"), ...list.map(([value, words]) => button(words, () => press(value), now === value ? "on" : "")));

// this page is still open and the server was put back to before the table: it draws, and a reload brings the older page
const NO_BUTTONS = { show: [], more: [], say: "" };

/** A card's buttons that this page draws. The page for this Mac sends an answer and put off, and draws no button for another press, whatever came along. */
const shownOf = (c) => (c.buttons?.show ?? []).filter((b) => !LOCAL || b.box || LOCAL.buttons.includes(b.id));
/** Here, or in Overview only? */
const mayPress = (c) => !LOCAL || shownOf(c).length > 0;

/** A card's buttons as the server gives them (`core/buttons.py`), in their order: its own answers, the box with the button beside it, and the rest.
 *  `key`: the box's. `before(press)`: what holds a press of the one beside the box back. */
function cardButtons(c, key, before = (press) => press()) {
  if (!mayPress(c)) return { answers: (c.choices?.length ?? 0) > 1 ? put(el("ul"), ...c.choices.map((x) => el("li", x))) : null, words: null, foot: [el("p", LOCAL.only, "st wait")] };
  const all = shownOf(c), at = all.findIndex((b) => b.box), beside = at < 0 ? null : all[at + 1];
  const best = (b, i) => { const out = button(b.label, unless([key], () => send(c, b.value)), b.main ? "main" : ""); if (c.recommended === i) out.append(el("span", "recommended", "rec")); return out; };
  const answers = all.filter((b) => b.id === "answer").map(best), rest = all.slice(at + 2).filter((b) => b.id !== "answer"), off = rest.find((b) => b.ask), fold = `snooze:${c.id}`;
  const said = (words) => (beside.id === "feedback" ? send(c, words, "discuss", [key]) : send(c, beside.id === "change" ? `Change: ${words}` : words, "answer", [key]));
  const back = all.find((b) => b.id === "back"); // of a card that is put off, its one button
  if (back) return { answers: put(el("div", undefined, "btns"), button(back.label, () => send(c, "", "back"), "main")), words: null, foot: [] };
  return { answers: answers.length ? put(el("div", undefined, "btns"), ...answers) : null,
    words: beside ? put(el("div"), wordsRow(key, all[at].box, beside.label, (words) => before(() => said(words)), beside.main), ...(beside.next ? [el("p", beside.next, "st next")] : [])) : null,
    foot: rest.length ? [put(el("div", undefined, "foot"), ...rest.map((b) => link(b.label, b.ask ? toggle(fold) : () => send(c, (drafts[key] ?? "").trim(), b.id, [key]), "quiet"))),
      off && open.has(fold) ? choicesRow(off.ask.map(([words, value]) => [value, words]), (when) => unless([key], () => send(c, when, "snooze"))()) : null].filter(Boolean) : [] };
}

function cardNode(c) {
  const out = cardShown(c);
  if (!c.private && !LOCAL) out.append(linkMore(c.id));
  return out;
}

function cardShown(c) {
  const out = el("section", undefined, "card"), key = `w:${c.id}`;
  if (c.private) {
    return put(out, byLine(c, projectOf(c)), thingTop(c, "card"), el("h3", "A private card"),
      el("p", LOCAL ? LOCAL.hidden : c.rec ? "Its words stay on the Mac. Answer it there." : `A private task has a question. Answer it on ${the(c.machine)}.`));
  }
  put(out, byLine(c, projectOf(c)), thingTop(c, "card"));
  if (later(c)) {
    const back = (c.buttons?.show ?? []).some((b) => b.id === "back"); // an older Mac can't bring one back: there it keeps its answers
    out.append(el("p", `Put off until ${dayWords(c.until)}.${back || LOCAL ? "" : " Answering it brings it back."}`, "st wait"));
    if (back) return put(out, ...copiable(c.title && c.kind === "plan" ? `Plan: ${c.title}` : c.text, (t) => laid(planRules.cardLines(t))), cardButtons(c, key).answers);
  }
  if (c.rec && c.kind === "plan") return put(out, ...planNodes(c));
  if (c.kind === "send" || c.kind === "heard") return put(out, ...guestNodes(c));
  if (!c.rec) { // one of gi's own tasks
    const found = foundNodes(c); // with it, the summary above the marked block has nothing to press: a page could have steered it too
    out.append(el("p", `${c.from} ${KIND[c.kind] ?? c.kind}: ${c.title}`, "st"), ...(found.length ? [el("p", c.text, "words")] : copiable(c.text, (t) => linked(el("p", undefined, "words"), t))), ...(c.proof ? [linked(el("p", undefined, "st"), c.proof)] : []), ...found);
  } else {
    out.append(...cardWords(c.text));
    if (c.title) out.append(el("p", `Task: ${c.title}`, "st"));
  }
  const talk = c.rec ? thread(c) : null;
  if (talk) out.append(talk);
  const { answers, words, foot } = cardButtons(c, key);
  return put(out, answers, words, ...foot, looked(c));
}

/** What a lookup found (`viewRules.found`): left for the person and the result in the marked block, then copy and the sites. */
function foundNodes(c) {
  const read = `read:${c.id}`, sites = `sites:${c.id}`, f = viewRules.found(c, open.has(read));
  if (!f) return [];
  const words = (tag, text, className) => linked(el(tag, undefined, className), text);
  const block = el("div", undefined, "made"), folding = () => link(f.fold, toggle(read), "open");
  put(block, el("p", viewRules.FOUND_HEAD, "who"), ...(f.left.length ? [el("p", "Left for you", "lab"), put(el("ul"), ...f.left.map((l) => words("li", l)))] : []),
    ...(f.result ? [...(f.left.length ? [el("p", "Result", "lab")] : []), words("div", f.shown, "res")] : []));
  const copy = f.copy && button("Copy the result", () => navigator.clipboard.writeText(f.result).then(() => { copy.textContent = "Copied"; }, () => { copy.textContent = "Can't copy here"; }), "link");
  const listed = f.sites.length && (f.sitesHead ? put(el("div"), link(`${f.sitesHead} ${open.has(sites) ? "▴" : "▾"}`, toggle(sites), "open"), open.has(sites) ? el("p", f.sites.join(", "), "st") : null)
    : el("p", f.sitesLine, "st"));
  return [f.fold && f.long && open.has(read) ? folding() : null, block, f.all ? copy : null, f.all ? listed || null : null, f.fold ? folding() : null].filter(Boolean);
}

const looked = (c) => { const words = viewRules.lookedAt(c); return words ? el("p", words, "st looked") : null; };

/** What is sent to the person outside, and what they answered (`core/guest.py`). Somebody else's words: as plain text, so none of it is a link or hidden. */
function guestNodes(c) {
  const key = `w:${c.heard ?? c.id}`, [head, ...rest] = c.text.split("\n\n"), out = [el("h3", headline(head)), el("p", afterHeadline(head), "words")];
  if (rest.length) out.push(el("blockquote", rest.join("\n\n"), "words"));
  if (c.summary.length) out.push(put(el("ul"), ...c.summary.map((s) => put(el("li"), `${s.split("\n")[0]} `, el("b", s.split("\n").slice(1).join(" "))))));
  const { answers, words, foot } = cardButtons(c, key);
  return [...out, thread(c), answers, words, ...foot, looked(c)];
}

function planNodes(c) {
  const key = `w:${c.id}`, text = plans[c.id], may = mayPress(c), out = [c.title ? el("h3", `Plan: ${c.title}`) : linked(el("h3"), headline(c.text))];
  if (c.title) out.push(linked(el("p", undefined, "words"), c.text));
  // which plan this is: its key never changes, and names its project
  out.push(el("p", c.id, "st")); // when it was asked stands in the line above
  if (c.summary.length) out.push(put(el("ul"), ...c.summary.map((s) => linked(el("li"), s))));
  const talk = thread(c);
  if (talk) out.push(talk);
  // the notes at the parts go with either button, so both are worked out at the press: typing draws nothing
  const noted = () => Object.entries(marks[c.id] ?? {}).filter(([, m]) => m && m !== "OK").map(([i]) => `v:${c.id}:${i}`);
  const reply = (form) => planReply(form, (i) => (noted().includes(`v:${c.id}:${i}`) ? drafts[`v:${c.id}:${i}`] : ""), (i) => picks[c.id]?.[i], drafts[key] ?? "");
  const all = shownOf(c), there = all.find((b) => b.id === "approve"), back = all.find((b) => b.id === "feedback");
  const goes = (form, which) => () => {
    const words = reply(form)[which];
    if (!words) return say("Type something first.", true);
    send(c, words, which === "feedback" ? "discuss" : "answer", [key, ...noted()]);
  };
  const { words: change, foot } = cardButtons(c, key, (press) => unless(noted(), press)()); // only the page for this Mac keeps this row: its Change takes no notes
  const boxed = () => (back ? box(key, all.find((b) => b.box).box) : change); // above the two buttons; the page for this Mac keeps its own row
  const bar = (form) => { const r = reply(form); return approveBar(r.words, r.label, goes(form, "approve"), back ? [back.label, goes(form, "feedback")] : null, r.notes, c.title, [there?.next, back?.next]); };
  if (!c.plan) return [...out, el("p", `Read this one ${ON_MAC}.`, "st wait"), change, ...foot];
  if (text === undefined) return [...out, el("p", "Loading the plan…", "st"), change, ...foot];
  if (text === null) return [...out, el("p", "Can't fetch the plan's text now.", "st wait"), link("Try again", () => { delete plans[c.id]; draw(); }), change, ...foot];
  const form = inParts(text);
  if (!form) return [...out, markdown(text), may ? boxed() : change, may ? bar(null) : null, ...foot].filter(Boolean);

  const mine = (marks[c.id] ??= {}), chosen = (picks[c.id] ??= {}), note = (i) => `v:${c.id}:${i}`;
  out.push(el("h4", "What is in it"));
  form.parts.forEach(([name, body], i) => {
    const fold = `part:${c.id}:${i}`, shown = open.has(fold), noted = mine[i] && mine[i] !== "OK"; // "Change" and "Ask": marks of before
    const part = put(el("div", undefined, "part"), put(button(undefined, toggle(fold), "head"), el("span", i + 1, "st"), el("span", `${name} ${shown ? "▴" : "▾"}`)));
    if (may) part.append(link(noted ? "− note" : "+ note", () => { mine[i] = noted ? undefined : "Note"; draw(); }));
    if (noted) part.append(box(note(i), "A change or a question about this part"));
    if (shown) part.append(put(el("div", undefined, "d"), markdown(body)));
    out.push(part);
  });
  if (form.choices.length) out.push(el("h4", "Choices for you"));
  form.choices.forEach(([question, options], i) => {
    const row = el("div", undefined, "btns");
    options.forEach((option, j) => {
      const b = button(option, () => { chosen[i] = j; draw(); }, (chosen[i] ?? 0) === j ? "on" : "");
      if (!j) b.append(el("span", "recommended", "rec"));
      b.disabled = !may;
      row.append(b);
    });
    out.push(linked(el("p"), question), row);
  });
  if (form.rest) {
    const fold = `rest:${c.id}`;
    out.push(link(open.has(fold) ? "Hide the rest of the plan" : "Read the rest of the plan", toggle(fold)));
    if (open.has(fold)) out.push(markdown(form.rest));
  }
  if (!may) return [...out, ...foot];
  return [...out, boxed(), bar(form), ...foot].filter(Boolean);
}

/** Two buttons side by side, each with its line of what happens next. */
const approveBar = (words, label, press, other, notes = [], plan = null, next = []) => {
  const one = (b, i) => put(el("div", undefined, "one"), b, ...(next[i] ? [el("small", next[i])] : []));
  return put(el("div", undefined, "bar"), put(el("span", words), ...[plan && `Plan: ${plan}`, ...notes].filter(Boolean).map((n) => el("small", n))),
    one(button(label, press, "main"), 0), other ? one(button(...other), 1) : null);
};

function finNode(f) {
  const out = el("section", undefined, "card");
  put(out, byLine(f, projectOf(f)), thingTop({ ...f, kind: "report" }, "fin"));
  if (f.private) return put(out, el("h3", "A private report"), el("p", LOCAL ? "Its words aren't on this page. Read it in Overview." : "Its words stay on the Mac. Read it there."));
  out.append(el("h3", f.title));
  if (f.left) out.append(linked(put(el("p"), el("b", "Left for you: ")), f.left));
  const fold = `rep:${f.id}`;
  out.append(link(open.has(fold) ? "Hide the report" : "Read the whole report", toggle(fold)));
  if (open.has(fold)) out.append(markdown(f.text));
  const [ask, no] = !LOCAL && f.buttons?.show || [], key = `fin:${f.id}`, on = f.thread ?? [];
  for (const m of on) out.append(bubble(m.you ? "You" : "Reply", m.text));
  if (!(f.pressed ?? []).some(going_)) out.append(...awaited(on, () => act(f.id, "not-right", on.at(-1).text)));
  if (no) out.append(wordsRow(key, ask.box, no.label, (words) => act(f.id, no.id, words, key), no.main));
  if (f.asks) out.append(...inside_(thingTalks("result", f.id)));
  for (const p of f.pressed ?? []) out.append(pressEntry(p));
  return out;
}

const who = (m) => (m.kind === "answer" || m.kind === "discuss" ? "you" : "to you");

function msgNode(m) {
  const out = put(el("section", undefined, "card"), byLine(m, projectOf(m)), thingTop(m, "msgs"));
  if (m.private) return put(out, el("h3", "A private message"), el("p", LOCAL ? "Its words aren't on this page. Read it in Overview." : "Its words stay on the Mac. Read it there."));
  if (m.about) out.append(el("p", `About: ${m.about}`, "st"));
  const talk = data.msgs.filter((x) => m.talk && x.talk === m.talk && !x.private).reverse(), lines = talk.length > 1 ? talk : [m];
  const said = new Set(lines.map((x) => x.text)); // a reply that is a line of its own shows once
  for (const x of lines) {
    out.append(bubble(who(x) === "you" ? "You" : "Reply", x.text));
    if (x.came && !said.has(x.came)) out.append(bubble("Reply", x.came));
  }
  if (viewRules.saidWord(m)) out.append(el("p", viewRules.saidWord(m), "st"));
  if (m.kind === "answer" && m.says) out.append(el("p", m.says, "st"));
  const card = m.card && data.cards.find((c) => c.id === m.card);
  return put(out, put(el("div", undefined, "foot"), card ? link("Open its card", () => inNeeds(card.id, "card")) : null,
    m.kind === "report" && data.fin.some((f) => f.id === m.id) ? link("Read the report", () => inNeeds(m.id, "fin")) : null));
}

/** Where a line of what was pressed leads: its topic, card or report, else its project. */
function wayTo(p) {
  const l = p.project && lineAt(p.project);
  if (projects().some((x) => x.topics.some((t) => t.id === p.card))) return () => level(ALL, p.card);
  for (const [type, list] of [["card", data.cards], ["fin", data.fin]]) if (list.some((x) => x.id === p.card)) return () => level(ALL, null, { id: p.card, type });
  return l ? () => level(p.project) : null;
}

function pressedNode(p) {
  const go = wayTo(p), out = put(go ? button(undefined, go, "card way") : el("div", undefined, "card"), put(el("div", undefined, "by"), el("b", projectOf(p)), el("span", when(p.at))));
  out.dataset.id = p.id;
  if (p.title) out.append(el("p", p.title));
  const [did, words] = p.do in PRESSED ? pressedWords(p) : p.do === "snooze" ? ["You put it off: ", SNOOZES.find(([value]) => value === p.text)?.[1] ?? p.text] : p.do === "back" ? ["You brought it back", ""]
    : [p.do === "discuss" ? "You wrote: " : "You answered: ", p.text || (p.private ? "(private)" : "(no words)")];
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
let sought = []; // by depth, as `tops`: what stood in the search box there, the user's own words

/** From a card, a result or a message to its topic, one level over it: Back comes to the same one, wherever that was opened. `x`: {id, type}, `null` for a task;
 *  {type: "list"}: from a line of Messages, the search or a view. `key`: the line of Projects, if it isn't the open one; then `id` may be null, for the project itself. */
function toTopic(id, x, key = proj !== null && topicOf(proj, id) ? proj : ALL) { // the topic may be another project's
  if (rising || wanted) return;
  quieted();
  const depth = history.state?.depth ?? 0;
  [tops[depth], sought[depth]] = [spot(), at("search").value];
  const from = placeNow();
  [proj, topic, leaf, over] = [key, id, null, x];
  history.pushState({ proj, topic, over, from, depth: depth + 1 }, "");
  draw();
  if (!wide.matches) scrollTo(0, 0);
  at("side").scrollTop = 0;
}

/** What is on the page now, for the way back to it. Only what it is, never its words: a card may turn private. */
const placeNow = () => ({ proj, topic, card: leaf && { id: leaf.id, type: leaf.type }, search: Boolean(at("search").value.trim()), msgs: place === "msgs", jobs: place === "jobs", mail: place === "mail" });

/** Its name, as it is now. */
function placeName({ proj: p, topic: t, card: c, search, msgs: m, jobs: j, mail: ml }) {
  if (c?.type === "mailpage") return c.id === MAIL_RULES.id ? MAIL_RULES.name : MAIL_LEAVE.name;
  if (c?.type === "job") return jobNamed(c.id)?.name ?? "Job";
  if (c?.type === "settings") return "Settings";
  if (c?.type === "talk") return headline(talkAt(c.id)?.rows[0].text ?? "Talk");
  if (c?.type === "link") return led?.name === c.id && led.got?.text ? headline(led.got.text).replaceAll("**", "") : "Back";
  if (c) {
    const x = c.type === "task" ? tasks().find((y) => y.id === c.id) : (c.type === "card" ? data.cards : c.type === "fin" ? data.fin : data.msgs).find((y) => y.id === c.id);
    return !x ? "Back" : c.type === "card" ? cardName(x) : x.title || headline(x.text);
  }
  const on = t && topicOf(p, t);
  if (on) return on.title;
  if (search) return "Search";
  if (p === ALL) return "All projects";
  return p !== null ? lineAt(p)?.name ?? "Projects" : ml ? "Mail" : j ? "Jobs" : m ? "Messages" : wide.matches ? "All projects" : "Projects";
}

/** Open this line (ALL: All projects; null: the list of them), topic or card. One entry in the history for each step taken, so Back goes there
 *  again step by step. `fresh`: picked from the list at the side, or from outside: the history gets the levels above it instead. */
function level(p, t = null, c = null, fresh = false) {
  if (rising) return; // Back is on its way, and where this would start from isn't known yet
  quieted();
  const depth = history.state?.depth ?? 0, path = levels(p, t, c);
  [tops[depth], sought[depth]] = [spot(), at("search").value];
  if (fresh) sought = []; // the levels put there have no search
  if (wanted) wanted = path;
  else if (!fresh) {
    if (p !== proj || t !== topic || c?.id !== leaf?.id) history.pushState({ proj: p, topic: t, card: c, over: null, from: placeNow(), depth: depth + 1 }, "");
  } else if (depth && !below(path, depth)) rewind(path, depth);
  else enter(path, depth);
  [proj, topic, leaf, over, kind, first, self, lostPress] = [p, t, c, null, "", null, null, null];
  if (c?.row) deaf = 0;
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
  if (!busy) quieted(); // an answer goes up by itself, and says that it is saved there
  if (history.state?.depth) {
    rising = true;
    return history.back();
  }
  over = null;
  if (leaf) leaf = null; else if (topic) topic = null; else proj = null; // shown without a way to it, as after the screen became wide
  draw();
}

addEventListener("popstate", (e) => {
  if (!rising && !wanted) quieted(); // the browser's own Back
  rising = false;
  if (wanted) { // on the way to somewhere else: now that the old levels are left, put the new ones on
    enter(wanted, 0);
    wanted = null;
    return;
  }
  if (!over) first = null; // from a topic back to the card that stood open by itself
  [proj, topic, leaf, over] = [e.state?.proj ?? null, e.state?.topic ?? null, e.state?.card ?? null, e.state?.over ?? null];
  at("search").value = sought[e.state?.depth ?? 0] ?? at("search").value;
  draw();
  backTo(tops[e.state?.depth ?? 0]);
  if (leaf?.type === "link" && led?.name !== leaf.id) look(leaf.id).then(draw, () => {}); // another link came between, or the page was opened again
});

/** A card or report, in "All projects": where a message's link goes. */
function inNeeds(id, type) {
  if (type === "fin" && place === "msgs" && !at("search").value.trim()) return level(null, null, { id, type }); // Back comes to Messages again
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
const cardsBy = (ids) => ids.map((id) => unheld().find((c) => c.id === id)).filter(Boolean);
const stepsDone = (t) => (t.steps.length ? `${t.steps.filter((s) => s.done).length} of ${t.steps.length} step${t.steps.length > 1 ? "s" : ""}` : "");
const howLong = (s) => (s >= 86400 ? `${Math.floor(s / 86400)} day${s < 172800 ? "" : "s"}` : s >= 3600 ? `${Math.floor(s / 3600)} hour${s < 7200 ? "" : "s"}` : `${Math.max(1, Math.floor(s / 60))} min`);

// --- the strip on top of a page in Details: whose turn it is and the one next thing, as the Mac said it (`strip` in core/view.js) ---
let lost = false; // the last try to get the list came to nothing
/** What is shown is old: since when, in words. "" while the Mac and the way to it are there. */
function asOf() {
  const shut = data.machines.find(away) ?? (lost ? data.machines[0] : null);
  return !shut ? "" : shut.at ? `as of ${when(shut.at)}` : "not heard yet";
}
const TURN_OF = { needs: "you", stopped: "desk", works: "runs", planned: "planned", blocked: "waits", done: "done" }; // by a topic's `list`: of a private one that is all there is
const short = (s) => (s >= 86400 ? `${Math.floor(s / 86400)}d` : s >= 3600 ? `${Math.floor(s / 3600)}h` : s >= 60 ? `${Math.floor(s / 60)}m` : "now"); // as the Mac says it

/** null: an older Mac doesn't say whose turn it is. */
function topOf(t) {
  if (t.private) {
    const top = viewRules.strip({ turn: TURN_OF[viewRules.listed(t)] });
    return top && { ...top, sub: "" };
  }
  const asked = t.turn === "you" && t.state === "needs" && cardsBy(t.cards).some((c) => !c.waiting); // its card says the question, right below
  const until = asOf() ? Date.parse(data.machines[0]?.at) || Date.now() : Date.now();
  return viewRules.strip({ ...t, act: t.answered ? "" : t.act, line: asked ? "" : lineOf(t), out: doneOf(t).out },
    !t.since ? "" : t.turn === "runs" ? short(until / 1000 - t.since) : stamp(new Date(t.since * 1000).toISOString()));
}

function stripNode(top) {
  const old = asOf(), sub = [top.sub, old].filter(Boolean).join(" · ");
  return put(el("div", undefined, `turn ${top.turn}${old ? " old" : ""}`), el("b", top.head), sub ? el("span", sub) : null);
}

/** The same on the page of a card, a result or a message: only where what is there says it. */
function thingTop(x, type) {
  if (type === "card") return x.waiting || later(x) ? null : stripNode(viewRules.strip({ turn: "you" }, stamp(x.at)));
  const fin = x.kind === "report" && !x.private && data.fin.find((f) => f.id === x.id);
  return fin && (!fin.left || NOTHING_LEFT.test(fin.left)) ? stripNode(viewRules.strip({ turn: "done" }, stamp(x.at))) : null;
}

/** Why it stands there. How long a session has sat idle is counted to when the Mac was last heard. */
function lineOf(t) {
  if (doneOf(t).out) return doneOf(t).out;
  if (t.answered) return "You answered. The Mac hasn't taken it yet.";
  const heard = data.machines[0]?.at;
  return t.since && heard ? t.line.replace("sat idle,", `sat idle for ${howLong(Date.parse(heard) / 1000 - t.since)},`) : t.line;
}

const cardName = (c) => (c.private ? `A private card. Answer it ${ON_MAC}.` : c.short || (c.kind === "plan" && c.title ? c.title : topLine(planRules.cardLines(c.text)[0]).replaceAll("**", "")));
/** Under its line: how long it takes and since when it waits. A server of before has no size. */
const cardNote = (c) => viewRules.lineWords([c.size?.words ?? (c.kind === "plan" ? "Plan" : ""), when(c.at)].filter(Boolean).join(" · "), c);

/** Opens what was written on a plan, a topic or a project there; Back comes to the list it was pressed in. false: it isn't such a line, or that place is gone. */
function whereAsked(x) {
  const to = viewRules.askedAt(x);
  if (!to) return false;
  const on = data.cards.some((c) => c.id === to.card);
  if (to.talk && talkAt(to.talk)) return openTalk(talkAt(to.talk).key, to.talk), true;
  if (on) level(at("search").value.trim() || place === "msgs" ? null : ALL, null, { id: to.card, type: "card" });
  else if (topicOf(ALL, to.topic)) {
    open.add(`page:${to.topic}:talks`); // it is in there
    keepFolds();
    toTopic(to.topic, { type: "list" }, ALL);
  } else if (to.project && lineAt(to.project)) toTopic(null, { type: "list" }, to.project);
  else return false;
  document.querySelector(`[data-said="${CSS.escape(x.at)}"]`)?.scrollIntoView({ block: "center" });
  return true;
}

/** A line of a list: a press gives it a page of its own, one level under where it is pressed. */
function row(x, type, noProject) {
  const b = button(undefined, () => {
    if (whereAsked(x)) return;
    const loose = at("search").value.trim() || place === "msgs"; // from the search or a message: Back comes there again
    if (type === "card" && !loose) return openCard(proj ?? ALL, topic, x.id);
    level(loose ? null : proj ?? ALL, loose ? null : topic, { id: x.id, type });
  }, "row"), t = el("span", undefined, "t");
  b.dataset.id = x.id;
  const sub = (words) => { if (words) t.append(el("span", words, "sub")); };
  if (type === "card") {
    b.append(el("span", undefined, "dot"));
    t.append(el("span", cardName(x), "short"));
    sub([cardNote(x), noProject ? "" : projectOf(x), x.waiting ? "awaiting a reply" : "", later(x) ? `put off until ${dayWords(x.until)}` : ""].filter(Boolean).join(" · "));
    return put(b, t);
  }
  b.append(el("span", type === "fin" ? "✓" : "›", type === "fin" ? "tick" : "st"));
  t.append(x.private ? `A private ${type === "fin" ? "report" : "message"}. Read it ${ON_MAC}.` : type === "fin" ? x.title : headline(x.began ?? x.text));
  if (x.fresh && type === "msgs") b.classList.add("fresh"); // a talk with a reply not read yet
  if (x.began && !x.private) sub(headline(x.newest));
  sub(viewRules.lineWords([noProject ? "" : x.project, type === "msgs" && !x.private ? who(x) : "", type === "msgs" ? viewRules.saidWord(x) : ""].filter(Boolean).join(" · "), { replied: x.replied, result: type === "fin" && x.thread?.length }));
  const under = type === "msgs" && !x.private ? viewRules.boxUnder(x) : null; // of a question from the box: until the talk is opened once
  if (under?.reply) t.append(el("span", under.reply, "under"));
  if (under?.words) t.append(el("span", under.words, "sub"));
  put(b, t, el("span", when(x.at), "s"));
  return under?.again && x.talk && !LOCAL ? put(el("div"), b, link("Send again", () => act(x.talk, "more", x.text))) : b;
}

/** The topic a card, a result, a message or a task is on, less the one that is open. */
const itsTopic = (has) => projects().filter((p) => p.project !== "Private").flatMap((p) => p.topics).find((t) => t.id !== topic && has(t));
const topicLink = (t, x) => link(`Topic: ${t.title} ›`, () => toTopic(t.id, x), "its");

const NODES = { card: cardNode, fin: finNode, msgs: msgNode };

/** What one line of a list is, by name, and all it is drawn from: it is drawn again only if that changes. */
const item = (x, type, noProject) => ({ key: `row:${type}:${x.id}`, sig: JSON.stringify([x, noProject, when(x.at)]), make: () => row(x, type, noProject) });

function node(x, type) {
  if (type === "card" && x.plan && plans[x.id] === undefined) fetchPlan(x.id);
  const mine = data.pressed.filter((p) => p.card === x.id), going = held.filter((h) => h.card.id === x.id).map((h) => h.n);
  const sig = [x, asOf(), when(x.at), going, !!leaf?.row, sentFrom[`fin:${x.id}`], mine, mine.length && waits(), [...open].filter((k) => k.includes(x.id)), marks[x.id], picks[x.id], plans[x.id] !== undefined && plans[x.id] !== null, plans[x.id] === null,
    type === "msgs" && data.cards.some((c) => c.id === x.card), x.asks && thingTalks("result", x.id).map((t) => t.sig)];
  const its = x.private ? null : itsTopic((t) => t.cards.includes(type === "msgs" ? x.card : x.id) || [t.page?.came, t.page?.answers].some((l) => l?.some((y) => y.of === x.id)));
  return { key: `open:${type}:${x.id}`, sig: JSON.stringify([sig, its?.id, its?.title]), make: () => {
    const out = NODES[type](x);
    if (type === "card") out.dataset.card = x.id;
    if (type === "card" && x.kind === "todo" && leaf?.row && cardNote(x)) out.querySelector(".by").after(el("p", cardNote(x), "st"));
    if (its) out.querySelector(".by").after(topicLink(its, { id: x.id, type }));
    return out;
  } };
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
const needs = () => unheld().filter((c) => !later(c));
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
    return [project, list, counted(list)];
  });
}

/** What needs the person, all projects: the first five lines, and one line for the rest, which a press shows fifty at a time. `parts`: [its heading or null,
 *  its things, how one is drawn, one that stands over other headings]. */
function firstFive(parts) {
  const key = "needs:all", { ALL_SHOWN } = viewRules, n = most.get(key) ?? ALL_SHOWN, out = [];
  let at = 0, total = 0, over = null;
  for (const [head, list, make, big] of parts) {
    if (big) { over = head; continue; }
    const some = list.slice(0, Math.max(0, n - at));
    total += list.length;
    if (!some.length) continue;
    out.push(...(over ? [over()] : []), ...(head ? [head()] : []), ...some.map(make));
    [at, over] = [at + some.length, null];
  }
  const hidden = total - at, press = () => { if (hidden) most.set(key, n + TASKS_SHOWN); else most.delete(key); draw(); };
  return [...out, ...(total > ALL_SHOWN ? [fixed(`more:${key}`, [hidden], () => put(el("div", undefined, "more"), link(hidden ? `${hidden} more` : "Show fewer", press)))] : [])];
}

/** A group as one line, until it is pressed: its name and number, and under them `words`, what helps most. `inside()`: what is in it. */
function foldLine(key, name, n, words, inside, extra) {
  if (!n) return [];
  const shown = open.has(key);
  return [fixed(`fold:${key}`, [name, n, words, shown, extra?.textContent], () => {
    const b = put(button(undefined, toggle(key), "fold"), el("span", shown ? "▾" : "▸"), put(el("span", undefined, "t"), put(el("span"), el("b", name), ` · ${n}`), words ? el("span", words, "sub") : null));
    b.setAttribute("aria-expanded", shown);
    return put(el("div", undefined, "foldline"), b, shown ? extra : null);
  }), ...(shown ? inside() : [])];
}
const folded = (key, name, list, make, extra) => foldLine(key, name, list.length, "", () => list.map(make), extra);

/** Open tasks as one line; opened, those to do and then the backlog. `make`: a task's line; `todo`: how the first are drawn, if not simply in their order. */
const taskFold = (key, name, now, back, make, todo = () => capped(key, now, make)) => foldLine(key, name, now.length + back.length, viewRules.taskWords(now.length, back.length), () => [...todo(),
  ...(back.length ? [sect(`back:${key}`, `Backlog · ${back.length}`, 0), ...capped(`back:${key}`, back, make)] : [])]);
/** The tasks that are due: more than three are one line. `lines()`: what is drawn of them. */
const dueFold = (key, due, lines) => (due.length <= viewRules.DUE_SHOWN ? lines() : foldLine(key, "Due", due.length, viewRules.lateWords(due.filter((t) => viewRules.isLate(t, today())).length), lines));
const today = () => new Date().toLocaleDateString("en-CA");

/** What needs the person on a line. The server says which cards and tasks ("t:" and its id) are its own; a card answered since is gone from them. */
const onLine = (l) => urgent([...cardsBy(l.ids).filter((c) => !later(c)), ...forMe().filter((t) => l.ids.includes(`t:${t.id}`))]);
const itsName = (x) => (isTask(x) ? x.title : cardName(x));
const MOST = 6, CUT = 5; // more than MOST of a state show CUT and "N more", as on the Mac

/** A line of the first level. `n`: how many cards on it need the person; then it says the first, else what `core/one_view.py` gave. */
function lineNode(key, name, n, side, sub, on) {
  return fixed(`line:${key}`, [name, n, side, sub, on], () => put(button(undefined, () => level(key, null, null, true), on ? "pl sel" : "pl"),
    put(el("span", undefined, "l"), put(el("b", name), count(n)), el("span", side, "c")), sub ? el("span", sub, "sub") : null));
}

const stateOf = (l) => (onLine(l).length ? "needs" : l.rest);

function projectLine(l, sel) {
  const mine = onLine(l), state = stateOf(l), waits = state === "blocked" ? (projects().find((p) => p.project === l.project)?.topics ?? []) : [];
  return lineNode(lineKey(l), l.name, mine.length, waits.some((t) => t.waiting) ? viewRules.backWords(waits) : l.side, mine.length ? itsName(mine[0]) : state === "done" || state === "tasks" ? "" : l.first, sel === lineKey(l));
}

const heading = (key, words) => fixed(`h:${key}`, words, () => el("h4", words));

// --- the jobs that run by themselves: their list under the word Jobs, and one job as its own page. Order and words: core/view.js ---

const jobsNow = () => Date.now() / 1000;
const jobList = () => (data?.jobs ? viewRules.jobs(data.jobs, jobsNow()) : null);
const jobNamed = (id) => jobList()?.parts.flatMap((p) => p.rows).find((j) => j.id === id);
const jobSaid = {}; // a job's id -> [what the server answered to the last press, it wasn't done]
let jobSure = null, jobBusy = null; // [a job's id, the button] that waits for the second yes, and the job a press is under way for

async function pressJob(id, what, more) {
  if (jobBusy || Date.now() - movedAt < 500) return;
  [jobBusy, jobSure, jobEdit, jobSaid[id]] = [id, null, null, ["Asking…", false]];
  draw();
  const same = JSON.stringify(["job", id, what, more]), press = nameOf(same, pressName);
  try {
    const r = await fetch("/job", { method: "POST", headers: { "Content-Type": "application/json", "X-Gi-Page": "answer" }, body: JSON.stringify({ id, do: what, press, ...more }), signal: AbortSignal.timeout(45000) }); // longer than the server is waited for
    const reply = await r.json();
    if (r.status !== 504) names.delete(same);
    jobSaid[id] = [reply.text, !reply.ok];
  } catch {
    jobSaid[id] = ["No reply, so it may have been done. Look at the job before you press again.", true];
  }
  [jobBusy, movedAt] = [null, Date.now()]; // a job turned off moves to Off: a tap meant for what stood there does nothing
  draw();
  load();
}

let jobEdit = null; // {id, was: the time shown when Change was pressed, draft, sure} while a job's time is picked, or {id, back: true}

/** "What starts it": the clock, Change, on or off, and the picker. What it offers is core/view.js's, as on the Mac. */
function jobBox(j) {
  const starts = viewRules.jobStarts(j);
  if (!starts) return null;
  const edit = jobEdit?.id === j.id ? jobEdit : null, editing = !!edit?.draft && starts.change;
  const row = (...list) => put(el("div", undefined, "btns"), ...list.filter(Boolean));
  const press = (words, on, cls) => { const b = button(words, on, cls); b.disabled = !!jobBusy; return b; };
  const ask = (next) => () => { [jobEdit, jobSure] = [next, null]; delete jobSaid[j.id]; draw(); };
  const send = ([what, choice], was) => pressJob(j.id, what, choice && { often: choice, was });
  const box = put(el("div", undefined, "starts"), el("h4", "What starts it"));
  if (starts.clock) box.append(row(el("span", starts.clock), starts.change && !editing ? press("Change", ask({ id: j.id, was: j.when, draft: viewRules.jobDraft(j) })) : null));
  const back = starts.back;
  if (back && !editing) {
    box.append(edit?.back ? row(press(back.sure, () => send(back.send, j.when), "main"), press("Cancel", ask(null)))
      : row(press(back.words, () => (back.sure ? ask({ id: j.id, back: true })() : send(back.send, j.when)))));
  }
  if (starts.press) {
    const [what, words] = starts.press, sure = jobSure?.[0] === j.id && jobSure[1] === what && viewRules.jobSure(j, what);
    if (sure) box.append(el("p", sure.ask, "st"), row(press(sure.yes, () => pressJob(j.id, what), "main"), press(sure.no, () => { jobSure = null; draw(); })));
    else box.append(row(el("span", starts.state), press(words, () => { if (!viewRules.jobSure(j, what)) return pressJob(j.id, what); [jobSure, jobEdit] = [[j.id, what], null]; delete jobSaid[j.id]; draw(); })));
  }
  if (!editing) return put(box, starts.why ? el("p", starts.why, "st") : null);
  const ed = viewRules.jobEditor(j, edit.draft, edit.sure);
  const set = (draft) => { Object.assign(edit, { draft, sure: false }); draw(); };
  const often = put(el("div", undefined, "often"), row(...ed.kinds.map(([kind, words, on]) => press(words, () => set(viewRules.jobPick(j, edit.draft, kind)), on ? "on" : ""))));
  for (const p of ed.picks) {
    const list = el("select");
    list.setAttribute("aria-label", p.label);
    for (const [value, words] of p.options) { const o = el("option", words); o.value = value; o.selected = value === p.value; list.append(o); }
    list.onchange = () => set(viewRules.jobSet(edit.draft, p.key, +list.value, p.at));
    often.append(put(el("label", undefined, "pick"), el("span", p.label, "c"), list, p.drop ? press("✕", () => set(viewRules.jobDropTime(edit.draft, p.at))) : null));
  }
  if (ed.add) often.append(row(press("+ a time", () => set(viewRules.jobAddTime(edit.draft)))));
  often.append(el("p", ed.price, ed.dear ? "st wait" : "st"), ...ed.notes.map((words) => el("p", words, "st")),
    row(ed.save ? press(ed.save, () => { if (!ed.ask) return send(viewRules.jobSend(j, edit.draft), edit.was); edit.sure = true; draw(); }, "main") : null, press("Cancel", ask(null))));
  return put(box, often);
}

/** An opened job's buttons and what the last press was answered with. */
function jobActions(j) {
  const [text, bad] = jobSaid[j.id] ?? [], out = [];
  const acts = (...list) => put(el("div", undefined, "btns"), ...list.map((b) => ((b.disabled = !!jobBusy), b)));
  const asked = jobSure?.[0] === j.id && j.press.includes(jobSure[1]) && !["pause", "resume"].includes(jobSure[1]) && jobSure[1], sure = asked && viewRules.jobSure(j, asked);
  if (sure) {
    if (sure.ask) out.push(el("p", sure.ask, "st"));
    out.push(acts(button(sure.yes, () => pressJob(j.id, asked), "main"), button(sure.no, () => { jobSure = null; draw(); })));
  } else if (viewRules.jobButtons(j).length) {
    out.push(acts(...viewRules.jobButtons(j).map(([what, words]) => button(words, () => { if (!viewRules.jobSure(j, what)) return pressJob(j.id, what); jobSure = [j.id, what]; delete jobSaid[j.id]; draw(); }))));
  }
  if (!bad && j.doing) delete jobSaid[j.id]; // it isn't said again once the run is over
  const says = bad ? text : j.doing ?? text; // how it stands, which moves on, over what this page was answered with
  if (says) out.push(el("p", says, bad ? "st no" : "st"));
  return out;
}

const JOBS_SHOWN = 3; // what ran before, until "Show all"

/** A job in the list. A review's second line is what came of it. With two sides another press takes the open one's place. */
function jobRow(j, now, sel) {
  return fixed(`job:${j.id}`, [j, sel === j.id, Math.floor(now / 60)], () => {
    const ring = j.status === "off" || j.status === "new", bad = !ring && j.status !== "ok", review = j.group === "review";
    const said = j.doing || (bad || j.status === "off" || !review ? viewRules.jobState(j) : viewRules.jobSaid(j) || viewRules.jobState(j));
    const show = () => {
      if (jobBusy !== j.id) delete jobSaid[j.id]; // what an earlier press was answered with, and a Pause left open
      jobSure = jobEdit = null;
      level(null, null, { id: j.id, type: "job" }, wide.matches);
    };
    return put(button(undefined, show, `pl jobl${bad ? " bad" : ""}${sel === j.id ? " sel" : ""}`),
      put(el("span", undefined, "l"), el("span", ring ? "○" : "●", `mark ${ring ? "planned" : bad ? "needs" : "done"}`), el("b", j.name), el("span", viewRules.jobRan(j, now), "c")),
      el("span", said, "sub"), j.asOf && review ? el("span", `as of ${j.asOf}`, "c") : null);
  });
}

/** Behind the gear: the views, what each Mac said of itself, and what is new. */
function settingsPage() {
  const { news = [], macs = [] } = data.about ?? {};
  const says = (m) => `${m.machine}: ${m.version ? `version ${m.version}` : "not an installed version"}, ${m.sources === 1 ? "1 source" : `${m.sources || "no"} sources`}`;
  return [fixed("settings:head", "", () => put(el("div", undefined, "jobshead"), el("h2", "Settings"))), ...phoneViews.settings(),
    fixed("settings:computers", macs, () => put(el("div", undefined, "about"), el("h3", "This computer"), ...(macs.length ? macs.map((m) => el("p", says(m))) : [el("p", "No computer has said anything yet.", "st")]))),
    fixed("settings:news", news, () => put(el("div", undefined, "about"), el("h3", "What's new"), ...news.flatMap((n) => [el("p", n.title), ...n.lines.map((words) => el("p", words, "st"))])))];
}

function jobsList(sel) {
  const now = jobsNow(), got = jobList();
  if (!got) return [empty("Loading…")];
  const out = [fixed("jobs:head", [got.head, got.notes], () => put(el("div", undefined, "jobshead"), el("p", got.head, "st"), ...got.notes.map((note) => el("p", note, "st no"))))];
  for (const part of got.parts) {
    const key = `jobs:${part.key}`, shut = part.folded && !open.has(key);
    out.push(heading(key, part.name));
    if (part.folded) out.push(more(key, shut ? `${part.fold} · show` : "hide"));
    if (!shut) out.push(...part.rows.map((j) => jobRow(j, now, sel)));
  }
  return out;
}

const webLink = (words, href) => {
  const a = el("a", words, "link");
  [a.href, a.target, a.rel] = [href, "_blank", "noreferrer"];
  return a;
};

/** One job: what it is for, when, its buttons, what came of it and what ran before, and the box to ask about it. */
function jobPage(id) {
  const now = jobsNow(), j = jobNamed(id), vault = data.jobs?.vault;
  if (!j) return [empty(data.jobs ? "That job isn't there any more." : "Loading…")];
  const key = `before:${id}`, whole = open.has(key), before = viewRules.jobBefore(j, now);
  const page = fixed(`jobpage:${id}`, [j, vault, whole, sentFrom[`on:job:${id}`], data.ask, data.boxes, Math.floor(now / 60), jobSaid[id], jobSure?.[0] === id && jobSure[1], JSON.stringify(jobEdit?.id === id && jobEdit), jobBusy], () => {
    const note = (words, name) => { const a = el("a", words, "link"); a.href = `obsidian://open?vault=${encodeURIComponent(vault)}&file=${encodeURIComponent(name)}`; return a; };
    const facts = el("dl", undefined, "facts");
    for (const [name, words] of viewRules.jobFacts(j, now)) facts.append(el("dt", name), el("dd", words));
    const bad = j.status !== "ok" && j.status !== "off" && j.status !== "new", newest = j.group === "review" && j.before?.[0];
    return put(el("div", undefined, "job"), put(el("div", undefined, "jobshead"), el("h2", j.name), bad || j.status === "off" ? el("p", viewRules.jobState(j), bad ? "st no" : "st") : null),
      facts, j.link.startsWith("https:") ? put(el("p", undefined, "st"), webLink("Open the result ›", j.link)) : null, ...jobActions(j), jobBox(j),
      ...(newest ? [el("h4", "What came of it"), el("p", viewRules.jobSaid(j), newest.failed ? "st no" : "st"), newest.note && vault ? put(el("p", undefined, "st"), note("Open the note ›", newest.note)) : null] : []),
      before.length ? el("h4", "Before") : null,
      ...(whole ? before : before.slice(0, JOBS_SHOWN)).map((b) => put(el("p", undefined, b.failed ? "ran no" : "ran"), el("span", b.when, "c"), b.note && vault ? note(b.words, b.note) : el("span", b.words))),
      before.length > JOBS_SHOWN ? put(el("div", undefined, "more"), link(whole ? "Show fewer" : `Show all ${before.length}`, toggle(key))) : null,
      ...inside_(thingFoot("job", id)));
  });
  return [page];
}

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
const pressed = (p) => fixed(`press:${p.id}`, [p, !!wayTo(p), p.state === "waiting" && waits()], () => pressedNode(p));

/** All projects: its views and what the pressed one shows (page.views.js). */
const allProjects = () => [fixed("head:all", "all", () => put(el("div", undefined, "head"), el("h3", "All projects"))), ...phoneViews.all()];

/** With no view pressed, first what needs the person, by project. `more`: something else that waits stands under it. */
function needsMe(more) {
  const waits = (t) => t.step || t.request; // a subtask and a family request wait for an answer
  const mine = forMe(), due = mine.filter((t) => !waits(t)); // a task that is only due asks less than what waits for an answer
  const family = mine.filter((t) => t.request); // these stand first, whatever the project
  const cards = [...needs().filter((c) => !c.waiting), ...mine.filter((t) => t.step && !t.request)];
  const few = due.length <= viewRules.DUE_SHOWN, lines = (list, name) => groups(list, name).map(([project, some, n]) => [() => sect(`${name}:${project}`, project, n), some,
    (c) => (isTask(c) ? taskItem(c) : item(c, "card", true))]);
  const asks = firstFive([...(family.length ? [[() => sect("family", "From the family", family.length), family, (t) => taskItem(t, false)]] : []), ...lines(cards, "group"),
    ...(few && due.length ? [[() => heading("due", `Due · ${due.length}`), [], null, true], ...lines(due, "due")] : [])]);
  return {
    asks: asks.length || due.length || more ? asks : [empty("Nothing needs you.")],
    due: few ? [] : dueFold("due", due, () => lines(due, "due").flatMap(([head, list, make]) => [head(), ...list.map(make)])),
  };
}

/** A task on the list that was put off. With no view pressed it stands under "Put off", as on the Mac; a view has it among its own. */
const putOff = (t) => (t.asleep ?? 0) > Date.now() && (t.state === "todo" || t.state === "doing");

/** Folded at the end of All projects, whatever is pressed. `view`: the one that is. */
function foldedAway(view) {
  const off = [...unheld().filter(later), ...(view ? [] : tasks().filter(putOff))], rest = data.pressed.filter((p) => p.state !== "unused" && p.state !== "taken"); // what the Mac has is in Messages
  return [
    ...(view?.what !== "result" ? folded("fin", viewRules.FINISHED, sorted("fin", data.fin), (f) => item(f, "fin"), sorter("fin")) : []),
    ...folded("pressed", "On its way", rest, pressed),
    ...folded("off", "Put off", off, (x) => (isTask(x) ? taskItem(x, false) : item(x, "card"))),
  ];
}

// --- the tasks ---------------------------------------------

const WHERE = { phone: "by phone", computer: "at the computer", home: "at home", errands: "out on errands", online: "online" };
const STATE = { doing: "in progress", waiting: "waiting", backlog: "backlog" };
const TASKS_SHOWN = 50;

/** The line a task is on: its project's, else its area's. */
const lineName = (t) => lineAt(t.under ?? `area:${t.area}`)?.name ?? t.under ?? "No project";

// --- a task's buttons ---------------------------------------

// Which buttons a task has, and their words, are the server's (`t.buttons`: which of `data.tasks.buttons`), and it refuses any other. Here: what is asked first, and what its line says once pressed.
const PLACES = ["home", "errands", "phone", "computer", "driving", "online"].map((p) => [p, p]);
const DAYS = [["today", "Today"], ["tomorrow", "Tomorrow"], ["week", "In a week"], ["none", "No date"]];
const DID = {
  done: () => "Done", doing: () => "In progress", off: () => "Not on it", backlog: () => "To the backlog",
  back: () => "Back on your list", snooze: (v) => `Put off: ${SNOOZES.find(([value]) => value === v)?.[1]}`, wait: (v) => `Waiting until ${v}`,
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
  for (const k of foldsOf(t)) open.delete(k);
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
const leaving = () => { for (const h of held) if (h.what !== "back") deliver(h); for (const [key, p] of signs) if (!p.sent) sendSign(key); for (const [id, p] of presses) if (!p.sent) sendTask(id); };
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
  return go;
}

// Done on a recurring task says which date was seen, so it is closed for that one only
const seen = (t, what) => (what === "done" && t.recurring && !t.request ? t.due ?? t.repeats_on ?? "" : "");

/** What a button asks before anything is sent. */
const ASKS = {
  snooze: (t) => [choicesRow(SNOOZES, (when) => pressTask(t, "snooze", when))], wait: (t) => [dateRow(t, "wait", "Wait")],
  due: (t) => [choicesRow(DAYS, (v) => pressTask(t, "due", v)), dateRow(t, "due", "Set date")], context: (t) => [choicesRow(PLACES, (v) => pressTask(t, "context", v), t.context)],
};
const foldsOf = (t) => [`more:${t.id}`, ...Object.keys(ASKS).map((what) => `asks:${what}:${t.id}`)];

/** Its buttons, those under More, and under the row it stands in what the open one asks: one at a time. */
function taskButtons(t) {
  const { show, more } = data.tasks.buttons?.[t.buttons] ?? NO_BUTTONS, [rest, ...asks] = foldsOf(t);
  const one = (b) => {
    if (!t.do.includes(b.id)) return toTask(t); // nothing to press: the way to the task itself
    if (!ASKS[b.id]) return button(b.label, () => pressTask(t, b.id, seen(t, b.id)), b.main ? "main" : "");
    const fold = `asks:${b.id}:${t.id}`, shown = open.has(fold);
    return button(b.label, () => { for (const k of asks) open.delete(k); if (!shown) open.add(fold); draw(); }, shown ? "on" : "");
  };
  const row = (list, last) => [put(el("div", undefined, "btns"), ...list.map(one), last), ...list.filter((b) => ASKS[b.id] && open.has(`asks:${b.id}:${t.id}`)).flatMap((b) => ASKS[b.id](t))];
  return put(el("div", undefined, "go"), ...row(show, more.length ? moreButton(rest) : null), ...(open.has(rest) ? row(more) : []));
}

const talkOnTask = (id) => (data.tasked ?? []).filter((x) => x.id === id).flatMap((x) => x.thread);

/** What was said on it, and Ask. The words go to its session, else to the front desk, as those of Ask on the Mac. */
function taskFoot(id) {
  const said = talkOnTask(id);
  return [...said.map((m, i) => fixed(`said:task:${id}:${i}`, m, () => bubble(m.you ? "You" : "Reply", m.text))), ...thingFoot("task", id, said)];
}

/** Two lines, no columns. A press opens it in its place, with its buttons. `noProject`: under its project's own name. */
function taskItem(t, noProject = true) {
  const key = `task:${t.id}`, on = open.has(key), name = noProject ? "" : lineName(t), p = presses.get(t.id);
  const did = p && !p.why ? `${DID[p.do](p.value)}${p.sent && !p.ok ? ", saving…" : ""}` : "";
  const asleep = (t.asleep ?? 0) > Date.now() ? `put off until ${new Date(t.asleep).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })}` : "";
  const sub = [did, name, WHERE[t.context] ?? t.context, t.minutes && `${t.minutes} min`, t.when, STATE[t.state], asleep, t.request && `from ${t.request}`].filter(Boolean).join(" · ");
  const parts = foldsOf(t).map((k) => open.has(k)), its = on && itsTopic((x) => x.made?.includes(t.id));
  return fixed(key, [t, data.tasks.buttons?.[t.buttons], on, on && [sentFrom[`on:task:${t.id}`], data.ask, talkOnTask(t.id)], sub, p?.sent, p?.why, parts, its?.id, its?.title], () => {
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
    if (its) out.append(put(el("div", undefined, "go"), topicLink(its, { id: t.id, type: "task" })));
    if (on && !did) out.append(taskButtons(t));
    if (on) out.append(...inside_(taskFoot(t.id)));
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
  const { long, cache } = viewRules.sessionTimes(s, Date.now());
  const words = [SESSION[s.state] ?? s.state, long, step ? `on ${step}` : ""].filter(Boolean).join(", ") + (s.role && s.role !== s.name ? ` (${s.role})` : "") + (s.kept && s.state !== "works" ? `. ${s.kept}` : "") + (cache ? ` · ${cache}` : "");
  return put(el("div", undefined, "ses"), el("span", s.state in { ended: 1, paused: 1 } ? "○" : "●", s.state === "works" ? "tick" : "st"),
    put(el("span", s.name, "t"), el("span", words, "sub")));
}

/** What the lines of these sessions say of time now: a part of a list that shows them is made anew when this changes. */
const timesSaid = (list) => list.map((s) => viewRules.sessionTimes(s, Date.now()));

/** Sessions as words: the live ones, the rest folded. */
function sessions(key, list, steps = []) {
  const live = list.filter((s) => !(s.state in { ended: 1, paused: 1 })), old = list.filter((s) => !live.includes(s)), shown = open.has(key);
  return put(el("div"), ...live.map((s) => sessionNode(s, steps)), ...(shown ? old.map((s) => sessionNode(s, steps)) : []),
    old.length ? link(shown ? "Show fewer" : `${old.length} earlier`, toggle(key), "quiet") : null);
}

/** `n`: its place in the order. `wait`: of one that waits, {words, day} as `waitGroups` in view.js gives them. */
function topicLine(t, n, wait) {
  const its = [t.state === "done" ? "" : stepsDone(t), t.page?.new ? `${t.page.new} new` : ""].filter(Boolean);
  const time = wait || t.begins ? null : viewRules.timeWords(t.time, t.state, Date.now());
  const words = wait ? [...wait.words, ...its].join(" · ") : time.sub || (t.state === "idea" ? t.line || STANDS.idea : lineOf(t));
  const sub = [words, viewRules.lastNews(t)].filter(Boolean).join(" · ");
  const side = wait ? wait.day : [time.side, ...its].filter(Boolean).join(" · ");
  return fixed(`topic:${t.id}`, [t.title, sub, side, viewRules.listed(t), n, time?.long], () => {
    const mark = n ? el("span", n, "st") : el("span", t.state === "done" ? "✓" : "●", `mark ${viewRules.listed(t)}`);
    return put(button(undefined, () => level(proj, t.id), "row"), mark,
      put(el("span", t.title, "t"), sub ? el("span", sub, time?.long ? "sub long" : "sub") : null), el("span", side, "s"));
  });
}

/** A line's page: what needs the person and the topics that are with the desk or worked on now; then a line each for the other states and the tasks; then the
 *  sessions on no topic. Which states are open comes with the projects (`OPEN` in core/topics.py); from an older Mac it doesn't, and all are. */
function projectView(l) {
  const key = lineKey(l), p = projects().find((x) => !l.area && (x.project ?? "") === key) ?? { topics: [], cards: [], sessions: [], queue: false, done: 0 };
  const side = p.topics.length ? `${p.done} of ${p.topics.length} done` : l.side;
  const out = [fixed(`head:${key}`, [l.name, side], () => put(el("div", undefined, "head"), el("h3", l.name), el("span", side, "st")))];
  if (!l.area && l.project && l.project !== "Private") {
    const note = data.notes?.[l.project], there = phoneViews.onProject({ project: l.project, area: String(note?.area ?? "").toLowerCase(), active: !!note?.active });
    out.push(...there.row);
    if (there.body) return [...out, ...there.body];
  }
  const b = l.area ? undefined : boxOf(l.project);
  if (b) out.push(...projectBox(b));
  else if (!l.area) out.push(...talkLines(l.project));
  else out.push(...thingFoot("area", l.area));
  const opened = projects().find((x) => x.open)?.open ?? Object.keys(STANDS);
  const of = (group) => p.topics.filter((t) => viewRules.listed(t) === group);
  const asks = lineCards(l), there = new Set(asks.map((c) => c.id));
  const bare = of("needs").filter((t) => !t.cards.some((id) => there.has(id))); // one whose question stands here isn't said twice: the opened question has the way to it
  const mine = tasks().filter((t) => (l.project !== null ? t.under === l.project : !t.under && t.area === l.area)), due = mine.filter((t) => t.needs);
  const n = asks.length + due.length + bare.filter((t) => !t.answered).length;
  const nothing = !mine.length && !asks.length && !p.topics.length && !p.sessions.length;
  if (asks.length || bare.length || due.length) {
    const steps = due.filter((t) => t.step || t.request), dated = due.filter((t) => !steps.includes(t)); // a subtask and a family request wait for an answer: never folded
    out.push(sect("needs", n ? `${STANDS.needs} · ${n}` : STANDS.needs, 0), ...asks.map((c) => item(c, "card", true)), ...bare.map((t) => topicLine(t)), ...steps.map((t) => taskItem(t)),
      ...dueFold(`due:${key}`, dated, () => dated.map((t) => taskItem(t))));
  } else if (!nothing) out.push(empty("Nothing needs you."));
  const group = (state) => {
    const list = of(state), nr = (i) => (state === "planned" && p.queue ? i + 1 : 0);
    const inside = () => (state === "blocked" ? viewRules.waitGroups(list).flatMap((g) => [...(g.name ? [sect(`wait:${g.name}`, `${g.name} · ${g.rows.length}`, 0)] : []), ...g.rows.map((r) => topicLine(r.topic, 0, r.topic.waiting && r))])
      : list.map((t, i) => topicLine(t, nr(i))));
    const name = STANDS[state];
    if (!opened.includes(state)) return foldLine(`state:${state}:${key}`, name, list.length, viewRules.stateTail(state, list), inside);
    return list.length ? [sect(state, `${name} · ${list.length}`, 0), ...inside()] : [];
  };
  const others = Object.keys(STANDS).filter((s) => s !== "needs" && s !== "done"), rest = mine.filter((t) => !t.needs);
  out.push(...others.filter((s) => opened.includes(s)).flatMap(group), ...others.filter((s) => !opened.includes(s)).flatMap(group),
    ...taskFold(`tasks:${key}`, "Tasks", rest.filter((t) => t.state !== "backlog"), rest.filter((t) => t.state === "backlog"), (t) => taskItem(t)), ...group("done"));
  if (nothing) out.push(empty("Nothing open"));
  if (p.sessions.length) out.push(sect("loose-sessions", "Sessions on no topic", 0),
    fixed(`ses:${key}`, [p.sessions, open.has(`ses:${key}`), timesSaid(p.sessions)], () => sessions(`ses:${key}`, p.sessions)));
  return out;
}

// --- writing and pressing on a topic's page and in a project's box ------------

// Which buttons a topic has, and their words, are the server's (`t.buttons`), and both it and the Mac refuse any other. Here: what was pressed, in words.
const PUT_OFF = [["1", "Put off till tomorrow"], ["7", "Put off a week"], ["30", "Put off a month"]];
const PRESSED = { box: "You: ", unfile: "Not this project", say: "You: ", ask: "You: ", more: "You: ", make: "Make it a topic", new: "New topic", start: "Start", room: "When there is room", "room-now": "Start it now", "room-off": "Not any more", done: "Done",
  reopen: "Put it back on the list", first: "First", off: "Put off", unblock: "Bring it back", "show-plan": "Show me the plan", "not-right": "Not right", ok: "OK", "ok-off": "Take the OK back", "hand-off": "Hand off", order: "Save this order" };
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
  if (p.do === "desk") return ["You pressed: ", "Send to the front desk"];
  if (p.do === "order") return ["You pressed: ", "Save this order"]; // its words are ids
  if (p.do === "ok" && p.text) return ["You pressed: ", "OK to all"]; // its words are a time and ids
  if (p.do === "off") return ["You pressed: ", PUT_OFF.find(([days]) => days === p.text)?.[1] ?? PRESSED.off];
  if (p.do === "box-on") return ["You: ", p.text.slice(p.text.indexOf(" | ") + 3)]; // before it stands what it was asked on
  return ["box", "say", "ask", "more"].includes(p.do) ? ["You: ", p.text] : p.text ? [`${PRESSED[p.do]}: `, p.text] : ["You pressed: ", PRESSED[p.do]];
}

function emptied(key, words) {
  if ((drafts[key] ?? "").trim() !== words) return; // more was typed meanwhile
  delete drafts[key];
  sentFrom[key] = (sentFrom[key] ?? 0) + 1;
}

/** `key`: the box whose words these are, emptied once they are saved; `typed`: what stands in it, if more than that is sent. */
async function act(id, what, words = "", key = null, typed = words) {
  if (busy || Date.now() - pickedAt < 500 || Date.now() - movedAt < 500) return;
  busy = true;
  sends++;
  say("Sending…");
  const same = JSON.stringify([id, what, words]), name = nameOf(same, pressName);
  let saved = false;
  try {
    const r = await fetch("/topic", { method: "POST", headers: { "Content-Type": "application/json", "X-Gi-Page": "answer" }, body: JSON.stringify({ id, do: what, words, press: name }), signal: AbortSignal.timeout(LIMIT) });
    const reply = await r.json();
    names.delete(same);
    saved = reply.ok;
    if (reply.ok) {
      if (key) emptied(key, typed);
      open.delete(`more:${id}`);
      open.delete(`ask:${id}`);
      movedAt = Date.now(); // the buttons may stand elsewhere now
      say(kept());
    } else say(reply.text, true);
  } catch {
    say("No reply, so it may not be saved. Press it again: it counts once.", true);
  }
  busy = false;
  draw();
  await load();
  return saved;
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

/** A box with its buttons under it, which wait for words: [[label, press(words)]], the first the main one. `rest`: the fold of those under More. */
function wordsBox(key, hint, list, more = [], rest = "", copy = null) {
  const made = ([label, press], main) => button(label, () => press((drafts[key] ?? "").trim()), main ? "main" : "");
  const all = list.map((b, i) => made(b, !i)), under = open.has(rest) ? more.map((b) => made(b)) : [];
  const check = () => { for (const b of [...all, ...under]) b.disabled = !(drafts[key] ?? "").trim(); };
  const out = put(el("div", undefined, "write"), box(key, hint, check), put(el("div", undefined, "btns"), ...all, more.length || copy ? moreButton(rest) : null, ...under, open.has(rest) ? copy : null));
  check();
  return out;
}

/** The address of a talk, a topic, a project or a card: this page's own, then `#kind/name`. The same form `task-session url` gives on the Mac. */
const linkTo = (kind, name) => `${location.origin}/#${kind}/${encodeURIComponent(name).replaceAll("%3A", ":").replaceAll("%2F", "/")}`;
function copyButton(kind, name) {
  const out = button("Copy link", () => navigator.clipboard.writeText(linkTo(kind, name)).then(() => { out.textContent = "Copied"; }, () => { out.textContent = "Can't copy here"; }));
  return out;
}
/** A card's "More", which has its link: opened and shut where it stands, so nothing else is drawn again. */
function linkMore(name) {
  const copy = copyButton("card", name), out = el("div", undefined, "btns");
  const more = link("More", () => {
    const shut = more.textContent === "More";
    more.textContent = shut ? "Less" : "More";
    if (shut) out.append(copy); else copy.remove();
  }, "quiet");
  return put(out, more);
}
const moreButton = (fold) => button(open.has(fold) ? "Less" : "More", toggle(fold), open.has(fold) ? "on" : "");
const adds = () => `Add as a task: ${talk?.agent ?? "the agent"} picks the project, which may not be this one.`;
const boxOf = (project) => (project ? (data.boxes ?? []).find((b) => b.project === project) : undefined);

/** One thing the person wrote and its reply, as bubbles, and what can be done about it. */
function talkNode(x, again, start) {
  const words = viewRules.sayWords(x), needs = viewRules.needsWords(x);
  const out = put(el("div", undefined, x.fresh ? "turn fresh" : "turn"), x.about ? el("p", `On “${x.about.slice(0, 60)}”`, "st") : null, bubble("You", x.text, when(x.at)),
    x.reply ? bubble("Reply", x.reply, x.reply_at ? when(x.reply_at) : "") : null, words ? el("p", words, "st") : null,
    x.state === "none" && again ? link("Send again", again) : null, needs ? el("p", needs, "st wait") : null, ...(x.did ?? []).map(didNode),
    x.nothing && !start ? el("p", x.nothing, "st") : null, start ? button("Start a session on it", start) : null);
  out.dataset.said = x.at; // a line of Messages or the search leads here
  if (x.fresh) out.dataset.fresh = "1"; // and "N new since you looked"
  return out;
}

/** One line of what the front desk did with a talk; a topic it started is a press away, if the page has it. */
function didNode(d) {
  const p = d.id && projects().find((p) => p.topics.some((t) => t.id === d.id));
  if (!p) return el("p", [d.words, d.title].filter(Boolean).join(" "), "st");
  return put(el("p", `${d.words} `, "st"), link(`${d.title} ›`, () => level(p.project ?? ALL, d.id)));
}

/** The talk the lines with this `of` make: on a project's page or on a topic's. null: the page doesn't have it. */
function talkAt(id) {
  const asked = viewRules.talks(data.ask?.quick).find((t) => t.id === id)?.rows; // on no project the page has a line for
  if (asked) return { rows: asked, key: asked[0].project ?? null, topic: null, since: null };
  for (const b of data.boxes ?? []) {
    const rows = viewRules.talks(b.quick).find((t) => t.id === id)?.rows; // from an older Mac a line has no `of`
    if (rows) return { rows, key: b.project, topic: null, since: projects().find((p) => p.project === b.project)?.since };
  }
  for (const p of projects()) {
    for (const t of p.topics) {
      const rows = (t.page?.talk ?? []).filter((x) => x.of === id);
      if (rows.length) return { rows, key: p.project, topic: t, since: t.page.since };
    }
  }
  return null;
}

const openTalk = (key, id) => level(key ?? ALL, null, { id, type: "talk" });

/** A talk's own page: the chat, oldest on top, the box, and Make it a topic. */
function talkPage(id) {
  const t = talkAt(id), pressed = (data.talked ?? []).filter((p) => p.card === id && going_(p)), key = `say:${id}`;
  if (!t) return [empty("That one is gone from the list.")];
  if (readNew?.id !== id) readNew = { id, from: t.rows.find((x) => viewRules.unread(x, t.since))?.at };
  const first = t.rows.findIndex((x) => x.at === readNew.from), read = t.rows.find((x) => x.read)?.read, newest = [newestReply(t.rows), viewRules.toRead(t.rows)].sort().at(-1);
  if (!read || Date.parse(newest) > Date.parse(read)) markSeen({ id }, { since: read, new: 1, new_at: newest }); // opening a talk is reading it
  const out = [t.topic ? fixed(`talk-topic:${id}`, t.topic.title, () => put(el("div", undefined, "more"), link(`Topic: ${t.topic.title} ›`, () => level(t.key, t.topic.id)))) : null];
  t.rows.forEach((x, i) => out.push(i === first ? fixed(`new:${id}`, "", () => el("div", "new", "newline")) : null,
    fixed(`turn:${id}:${x.at}`, [x, when(x.at), first >= 0 && i >= first], () => talkNode({ ...x, fresh: first >= 0 && i >= first }, x.of && !LOCAL ? () => act(id, "more", x.text) : null,
      !LOCAL && t.topic && x.needs && !x.did && !x.desk && i === t.rows.length - 1 && (t.topic.do ?? []).includes("start") && !(t.topic.pressed ?? []).some((p) => p.do === "start" && going_(p)) ? () => act(t.topic.id, "start") : null))));
  const filed = !t.topic && t.rows[0].box && t.key; // a question from Messages, on the project its words name
  if (filed) out.unshift(fixed(`talk-project:${id}`, filed, () => put(el("div", undefined, "more"), link(`Project: ${filed} ›`, () => toTopic(null, { type: "list" }, filed)))));
  if (!t.rows[0].of || LOCAL) return out.filter(Boolean); // that Mac can't go on with one yet
  out.push(...pressed.map(pressRow), fixed(key, [id, sentFrom[key]], () => wordsBox(key, "Ask. The reply comes here.", [["Ask", (words) => act(id, "more", words, key)]])));
  const more = `more:${id}`;
  const desk = t.rows[t.rows.length - 1].send && !pressed.some((p) => p.do === "desk");
  out.push(fixed(more, [open.has(more), desk], () => put(el("div", undefined, "btns"), moreButton(more),
    open.has(more) && desk ? button("Send to the front desk", () => act(id, "desk")) : null, open.has(more) ? copyButton("talk", id) : null)));
  if (!t.topic && !pressed.some((p) => p.do === "make")) out.push(fixed(`make:${id}`, "", () => put(el("div", undefined, "btns"), button("Make it a topic", () => act(id, "make")))));
  if (filed && boxThere() && !pressed.some((p) => p.do === "unfile")) out.push(fixed(`unfile:${id}`, "", () => put(el("div", undefined, "btns"), button("Not this project", () => act(id, "unfile")))));
  return out.filter(Boolean);
}

/** The talks of a foot, a line each: what it began with and the newest words. A project's (`b`: its box, if it has one) with those of its topics, or
 *  one topic's (`t`). The newest ten, then "N older". */
function talkLines(project, b, t) {
  const p = projects().find((p) => (p.project ?? "") === (project ?? ""));
  const on = (rows, since, under, key) => viewRules.talks(rows).map((x) => ({ ...x, since, under, key }));
  const theirs = (one) => on(one.page?.talk, was?.id === one.id ? was.since : one.page?.since, t ? "" : one.title, project);
  const all = t ? theirs(t) : [...on(b?.quick, b && wasOn?.id === b.id ? wasOn.since : p?.since, "", project), ...(p?.topics ?? []).flatMap(theirs)].sort((a, b) => (a.last < b.last ? 1 : a.last > b.last ? -1 : 0));
  const fold = `talks:${t?.id ?? project}`, shown = open.has(fold) ? all : all.slice(0, 10), older = all.length - shown.length + (b?.older ?? 0);
  return [...shown.map(({ id, rows, last, since, under, key }) => {
    const seen = lookedAt[id] >= newestReply(rows); // opened here: the Mac may not have taken it in yet
    const unread = !seen && rows.some((r) => viewRules.unread(r, since));
    return fixed(`talk:${t?.id ?? project}:${id}`, [rows, under, unread, when(last)], () => {
      const x = rows[rows.length - 1], on = rows[0].about && `On “${rows[0].about.slice(0, 60)}”`, out = put(el("button", undefined, unread ? "talk fresh" : "talk"), el("b", rows[0].text),
        el("span", [under, on, viewRules.didWords(x) || viewRules.needsWords(x) || x.reply || viewRules.sayWords(x) || x.text].filter(Boolean).join(" · "), "st"), el("span", when(last), "st"));
      out.onclick = () => openTalk(key, id);
      out.dataset.said = rows[0].at;
      if (unread) out.dataset.fresh = "1";
      return out;
    });
  }), older > 0 ? fixed(`${fold}:older`, [older, open.has(fold)], () => (open.has(fold) || all.length <= 10 ? el("p", `${older} older: ${ON_MAC}`, "st more") : put(el("div", undefined, "more"), link(`${older} older`, toggle(fold))))) : null].filter(Boolean);
}

/** The talks on a result, an area or a job (`thing` in core/talks.py), the newest five, a line each. They are among those of the project or topic they went to. */
function thingTalks(kind, id) {
  const from = (rows, since) => (rows ?? []).map((x) => ({ ...x, since })), of = (b) => projects().find((p) => p.project === b.project)?.since;
  const all = [...from(data.ask?.quick), ...(data.boxes ?? []).flatMap((b) => from(b.quick, of(b))), ...projects().flatMap((p) => p.topics.flatMap((t) => from(t.page?.talk, t.page?.since)))];
  return viewRules.talks(all).filter(({ rows }) => rows[0].thing?.kind === kind && rows[0].thing.id === id).slice(0, 5).map(({ id: of, rows, last }) => [of, rows, last, !(lookedAt[of] >= newestReply(rows)) && rows.some((r) => viewRules.unread(r, r.since))]).map(([of, rows, last, unread]) => fixed(`talk:${kind}:${id}:${of}`, [rows, unread, when(last)], () => {
    const x = rows[rows.length - 1], out = put(el("button", undefined, unread ? "talk fresh" : "talk"), el("b", rows[0].text), el("span", viewRules.didWords(x) || viewRules.needsWords(x) || x.reply || viewRules.sayWords(x) || x.text, "st"), el("span", when(last), "st"));
    out.onclick = () => openTalk(talkAt(of)?.key, of);
    return out;
  }));
}
const inside_ = (rows) => rows.map((x) => x.make()); // a list's rows, inside a card

/** Ask on an area, a job or a task, and its talks: the box on Messages takes the words, with what they are asked on before them. `said`: a press that is there already isn't drawn twice. */
function thingFoot(kind, id, said = []) {
  if (LOCAL || !data.ask?.on) return [];
  const key = `on:${kind}:${id}`, start = `${kind} ${id} | `;
  return [fixed(key, [data.ask.id, sentFrom[key]], () => wordsBox(key, "Ask. The reply comes here.", [["Ask", (words) => act(data.ask.id, "box-on", start + words, key, words)]])),
    ...(data.ask.pressed ?? []).filter((p) => p.do === "box-on" && p.text.startsWith(start) && !said.some((m) => m.you && m.text === p.text.slice(start.length) && Date.parse(m.at) >= Date.parse(p.at))).map(pressRow), ...thingTalks(kind, id)];
}

const newestReply = (rows) => rows.map((x) => x.reply_at ?? "").sort().at(-1) ?? "";

/** With Overview shut the Mac is heard but takes nothing in: after some minutes the page says what it waits for. */
const waitsFor = (p) => (data.machines.some(away) && ["box", "box-on"].includes(p.do) ? "Waits for the Mac. It is asked when the Mac wakes." : !data.machines.some(away) && Date.now() - Date.parse(p.at) > 180000 ? "Kept. The Mac takes it once Overview is open there." : kept());

/** What was pressed and what became of it. That it is on its way is said by the machine that took it, not by whether the Mac is awake. */
function pressRow(p) {
  return fixed(`on:${p.id}`, [p, p.state === "waiting" && waitsFor(p), when(p.at)], () => pressEntry(p));
}

function pressEntry(p) {
  const [did, words] = pressedWords(p);
  return entry(false, put(el("span"), el("b", did), words), p.at,
    p.state === "waiting" ? el("p", waitsFor(p), "st wait") : p.state === "claimed" ? el("p", "On its way…", "st") : el("p", notUsed(p), "st no"));
}

const going_ = (p) => p.state !== "unused";

/** Is something of the person's on its way? Then the page looks more often. */
function underWay() {
  if (!data || data.machines.some(away)) return false;
  const fresh = (x) => Date.now() - Date.parse(x.at) < 600000;
  return [...projects().flatMap((p) => p.topics.map((t) => [t.pressed, t.page?.talk])), ...(data.boxes ?? []).map((b) => [b.pressed, b.quick]), [data.ask?.pressed, data.ask?.quick], [data.talked, []], ...projects().map((p) => [p.pressed, []]), ...data.fin.map((f) => [f.pressed, []])]
    .some(([pressed, talk]) => (pressed ?? []).some((p) => going_(p) && fresh(p)) || (talk ?? []).some((x) => x.state === "way" && fresh(x)));
}

/** Under a project's name: the box, what was pressed there, and the quick questions with their replies. */
function projectBox(b) {
  const key = `box:${b.id}`, sent = b.pressed ?? [], rest = `more:${b.id}`, { show, more } = !LOCAL && b.buttons || NO_BUTTONS;
  const made = (x) => [x.label, (words) => (x.id === "task" ? addThere(words, key) : act(b.id, x.id, words, key))];
  const p = projects().find((p) => p.project === b.project), made_ = (p?.topics ?? []).filter((t) => t.page?.unopened);
  return [...(show.length ? [fixed(key, [b.id, sentFrom[key], adds(), open.has(rest)], () => put(el("div"), wordsBox(key, show[0].box, show.slice(1).map(made), more.map(made), rest, copyButton("project", b.project)), open.has(rest) && more.length ? el("p", adds(), "st note") : null))] : []),
  ...made_.map((t) => fixed(`made:${t.id}`, t.title, () => put(el("div", undefined, "more"), link(viewRules.newTopic(t.title), () => level(b.project, t.id))))),
  ...talkLines(b.project, b), ...sent.map(pressRow)];
}

// --- signing off what is done: the same buttons on a topic's page and on its line in a list, from the server ---

const signs = new Map(); // what was signed here -> {timer, sent, why, name}, until the list has it: OK waits four seconds for Undo, as Done on a task does

/** `of`: [[id, words]], a topic, or the projects of an "OK to all", each with a time and the ids of those it signs. */
function sign(key, of) {
  if (signs.get(key) && !signs.get(key).why || Date.now() - movedAt < 500) return;
  signs.set(key, { of, name: signs.get(key)?.name ?? of.map(pressName), timer: setTimeout(() => sendSign(key), UNDO) }); // pressed again after no reply it is the same press
  draw();
}

async function sendSign(key) {
  const p = signs.get(key);
  if (!p || p.sent) return;
  clearTimeout(p.timer);
  p.sent = true;
  sends++; // a list asked for before this is from before it
  draw();
  try {
    for (const [i, [id, words]] of p.of.entries()) {
      const r = await fetch("/topic", { method: "POST", headers: { "Content-Type": "application/json", "X-Gi-Page": "answer" }, keepalive: true, body: JSON.stringify({ id, do: "ok", words, press: p.name[i] }), signal: AbortSignal.timeout(LIMIT) });
      const reply = await r.json();
      if (!reply.ok) { p.why = reply.text; p.name = null; break; }
    }
    if (!p.why) { p.ok = ++sends; say(kept()); }
  } catch {
    p.why = "No reply, so it may not be saved. Press it again: it counts once.";
  }
  draw();
  await load();
}

/** The button that signs, or its Undo, or that it is on its way. `sent`: what was pressed there, as the server has it. */
function signButton(key, label, of, main, sent = []) {
  const p = signs.get(key);
  if (p && !p.why && !p.sent) return button("Undo OK", () => { clearTimeout(p.timer); signs.delete(key); draw(); }, "main");
  if (p && !p.why || sent.some((x) => x.do === "ok" && going_(x))) return el("span", "OK, on its way…", "st");
  return button(label, () => sign(key, of), main ? "main" : "");
}

/** What a topic's own buttons are drawn from, beside the topic. */
const doneSig = (t) => { const p = signs.get(t.id); return [t.buttons, t.pressed, p && [!!p.sent, p.why], open.has(`wrong:${t.id}`), sentFrom[`wrong:${t.id}`]]; };

/** Its buttons once it is done, and under them the box of Not right. */
function doneButtons(t) {
  const list = !LOCAL && t.buttons?.show || [], fold = `wrong:${t.id}`, ask = list.find((b) => b.words), held = (id) => (t.pressed ?? []).some((p) => p.do === id && going_(p));
  const one = (b) => {
    if (b.id === "ok") return signButton(t.id, b.label, [[t.id, ""]], b.main, t.pressed);
    const out = button(b.label, b.words ? toggle(fold) : () => act(t.id, b.id), open.has(fold) && b.words ? "on" : b.main ? "main" : "");
    out.disabled = held(b.id);
    return out;
  };
  return [put(el("div", undefined, "btns"), ...list.map(one)), signs.get(t.id)?.why ? el("p", signs.get(t.id).why, "st no") : null,
    ask && open.has(fold) && !held(ask.id) ? wordsRow(fold, ask.words.ask, ask.words.send, (words) => act(t.id, ask.id, words, fold), true) : null].filter(Boolean);
}

/** The box at the bottom of a topic, and its buttons as the server gives them. */
function topicBox(t) {
  if (LOCAL) return [];
  const rest = `more:${t.id}`;
  const own = () => fixed(`link:${t.id}`, open.has(rest), () => put(el("div", undefined, "btns"), moreButton(rest), open.has(rest) ? copyButton("topic", t.id) : null));
  if (!t.do?.length) return [own()];
  const key = `say:${t.id}`, ask = `ask:${t.id}`, { show, more, say: words } = t.buttons ?? NO_BUTTONS;
  const held = new Set((t.pressed ?? []).filter(going_).map((p) => p.do)); // pressed, and not yet seen on this page
  const one = (b) => {
    const out = button(b.label, b.ask ? toggle(ask) : () => act(t.id, b.id), b.main ? "main" : "");
    out.disabled = held.has(b.id);
    return out;
  };
  const shown = [...show, ...(open.has(rest) ? more : [])], off = shown.find((b) => b.ask && !held.has(b.id));
  return [
    fixed(key, [t.id, sentFrom[key]], () => wordsBox(key, "Ask. The reply comes here.", [["Ask", (words) => act(t.id, "say", words, key)]])),
    doneOf(t).out ? fixed(`do:${t.id}`, doneSig(t), () => put(el("div", undefined, "does"), ...doneButtons(t))) : fixed(`do:${t.id}`, [t.buttons, [...held], open.has(rest), open.has(ask)], () => put(el("div", undefined, "does"), words ? el("p", words, "st") : null,
      put(el("div", undefined, "btns"), ...show.map(one), moreButton(rest), ...(open.has(rest) ? [...more.map(one), copyButton("topic", t.id)] : [])),
      off && open.has(ask) ? choicesRow(off.ask.map(([label, days]) => [days, label]), (days) => act(t.id, "off", days)) : null)),
    ...(doneOf(t).out ? [own()] : []),
  ];
}

// --- a topic's page: what the Mac's has (`topicView` in the Overview tab's lib.js), from the lines the Mac wrote for this page.
// Nothing is worked out about who may see what: a private word was covered before it left the Mac.
let was = null; // {id, since}: when the open topic had been looked at before this opening, so that what is new stays marked while it is open
const lookedAt = {}; // topic id: the newest new thing that the Mac has been told was seen
const SHOWN = 10; // of what came out and of answers: the newest, and "N more"
const NOTHING_LEFT = /^\W*(nothing|none)( is)?( left)?\W*$/i;

/** Opening a topic is a press: what was on it is seen, on the Mac too. A look alone changes nothing there. */
async function markSeen(t, page = t.page) {
  if (LOCAL) return;
  const newest = page?.new_at ?? "";
  if (!page || document.hidden || (page.since && !page.new && !page.unopened) || lookedAt[t.id] === newest) return;
  lookedAt[t.id] = newest;
  try {
    const r = await fetch("/answer", { method: "POST", headers: { "Content-Type": "application/json", "X-Gi-Page": "answer" }, keepalive: true,
      body: JSON.stringify({ id: t.id, do: "seen", words: newest }), signal: AbortSignal.timeout(LIMIT) });
    if (!r.ok) delete lookedAt[t.id];
  } catch {
    delete lookedAt[t.id]; // the next list says it again
  }
}

let readNew = null; // {id, from}: the first unread line of the open talk, as it was when it was opened
let wasOn = null; // the same of a project's page, whose news are the replies to quick questions
/** Topics and projects with something new, the newest first, less what is open: [{project, id, title, at}]. */
const news = () => projects().flatMap((p) => [...(p.new && (topic || proj !== p.project) ? [{ project: p.project, id: null, title: `${p.new === 1 ? "1 reply" : `${p.new} replies`} for you: ${p.project}`, at: p.new_at }] : []),
  ...p.topics.filter((t) => t.page?.new && t.id !== topic).map((t) => ({ project: p.project ?? "", id: t.id, title: `Next new: ${t.title}`, at: t.page.new_at }))])
  .sort((a, b) => (Date.parse(b.at) || 0) - (Date.parse(a.at) || 0));

/** The bar on top: the way up, and the way to the next topic with something new. Each name is cut off where it doesn't fit, never wrapped. */
function bar(words, press = up) {
  const next = news()[0];
  return fixed(`back:${words}:${press === up}`, [words, next], () => put(el("div", undefined, "up"),
    words ? link(`‹ ${words}`, press, "to") : null, next ? link(`${next.title} ›`, () => level(next.project, next.id), "next") : null));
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
  return [older && all ? el("p", `${older} older: ${ON_MAC}`, "st more") : null,
    all ? null : put(el("div", undefined, "more"), link(`${list.length - keep} more`, toggle(key))), ...(all ? list : list.slice(-keep)).map((x) => x.node)];
}

/** One thing on the page: its words, when it was at the right, and what goes under. */
function entry(fresh, words, at, ...under) {
  return toldEntry(fresh, words, when(at), ...under);
}

/** `told`: when, already in words. */
function toldEntry(fresh, words, told, ...under) {
  const out = put(el("div", undefined, "entry"), put(el("div", undefined, "l"), words, el("span", fresh ? `new · ${told}` : told, fresh ? "when new" : "when")),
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

/** What the user decided on: the plan's text opens under its line, the picture in a tab of its own. */
function decidedNode(x) {
  const key = `decided:${x.id}`, shown = open.has(key);
  return fixed(key, [x, when(x.at), shown, shown && plans[x.id]], () => {
    const words = `${x.head}, ${when(x.at)}`;
    const head = /^https:\/\//.test(x.url) ? Object.assign(el("a", words, "web"), { href: x.url, target: "_blank", rel: "noopener noreferrer" }) : !x.opens ? el("span", words) : link(`${shown ? "▾" : "▸"} ${words}`, () => {
      if (!open.delete(key)) {
        open.add(key);
        if (!plans[x.id]) fetchPlan(x.id); // it never changes
      }
      draw();
    });
    const out = put(el("div", undefined, "entry"), head, x.sub ? el("p", x.sub, "st") : null);
    if (shown) out.append(plans[x.id] ? markdown(plans[x.id]) : el("p", plans[x.id] === null ? "Can't get it now. Press the name twice to try again." : "Loading…", "st"));
    return out;
  });
}

/** The same order as on the Mac (`topicView` in the Overview tab's lib.js): the strip, what needs the person, Next, Done, and the rest folded, each fold with
 *  how much is in it and what of that is new. */
function topicView(t) {
  const page = t.page, id = t.id;
  if (was?.id !== id || page?.new) was = { id, since: page?.since };
  const since = was.since, fresh = (at) => Boolean(since && at && Date.parse(at) > Date.parse(since));
  const answers = (page?.answers ?? []).map((a) => ({ ...a, fresh: fresh(a.at) }));
  const came = (page?.came ?? []).map((x) => ({ ...x, fresh: x.kind !== "you" && fresh(x.at) || (x.thread ?? []).some((m) => !m.you && fresh(m.at)) }));
  const talk = (page?.talk ?? []).map((x) => ({ ...x, fresh: viewRules.unread(x, since) }));
  const count = [...answers, ...came, ...talk].filter((x) => x.fresh).length + (page?.asked ?? []).filter(fresh).length;
  const top = topOf(t), over = doneOf(t), side = stepsDone(t), list = viewRules.listed(t), done = t.state === "done", shut = [], parts = {};
  const some = (list) => list.filter((x) => x.fresh).length;
  const shutFold = (key, name, n, news, make, sig, tail = "") => {
    if (news) shut.push(`page:${id}:${key}`);
    return fold(`page:${id}:${key}`, [name, n, news && `${news} new`, tail].filter(Boolean).join(" · "), make, sig);
  };

  parts.strip = [fixed(`head:${id}`, [t.title, side, top, asOf(), list, lineOf(t), over.see, over.status === "signed" && when(over.at)], () => put(el("div", undefined, "head"), el("h3", t.title),
    side ? el("p", side, "st") : null,
    top ? stripNode(top) : put(el("p"), el("b", STANDS[list], `mark ${list}`), lineOf(t) && lineOf(t) !== STANDS[list] ? `. ${lineOf(t)}` : ""),
    over.see ? linked(el("p", undefined, "fact"), `See it: ${over.see}`) : null, over.status === "signed" ? el("p", `Signed off ${when(over.at)}`, "st") : null))];

  // what stands open or is done, as the lines of a step
  const next = t.steps.find((s) => !s.done), on = new Set(t.sessions.filter((s) => s.state === "works" || s.state === "waits").map((s) => s.step));
  const ahead = t.steps.filter((s) => !s.done).map((s) => {
    const here = on.has(s.n) || (t.state === "stopped" || t.state === "works" && !on.size) && s === next;
    return { mark: here ? "●" : "○", here, name: s.name, side: here ? (list === "works" ? "now" : "here") : s.work ?? "" };
  });
  if (page && !done) {
    if (page.waits && !top?.head.includes(page.waits.replace(/^waits for /i, ""))) ahead.push({ mark: "", name: `Waits for: ${page.waits}`, side: "" });
    // the written next line stands first, unless an open step or the strip says it already
    const written = t.steps.length && !next ? "All steps done." : page.next;
    if (written && !top?.head.includes(written) && !ahead.some((s) => s.name && (s.name.includes(written) || written.includes(s.name)))) ahead.unshift({ mark: "", name: written, side: "" });
  }
  const made = tasks().filter((x) => (t.made ?? []).includes(x.id)).map((x) => x.title), time = t.time?.counted ? `${t.time.left}. ${t.time.counted}` : "";
  const holds = t.private ? [] : projects().flatMap((p) => p.topics).filter((o) => o.id !== id && (o.waiting?.on === t.title || o.waiting?.on?.startsWith(`${t.title}, `))).map((o) => ({ id: o.id, title: o.title }));
  const inNext = [ahead, made, holds, time];
  parts.next = inNext.some((x) => x.length) ? [sect(`next:${id}`, "Next", 0), fixed(`next:${id}`, inNext, () => put(el("div"),
    ...ahead.map((s) => put(el("div", undefined, "step"), el("span", s.mark, s.here ? "tick" : "st"), el("span", s.name, "t"), s.side ? el("span", s.side, "st") : null)),
    ...made.map((x) => el("p", `For you to do: ${x}`, "made")), ...holds.map((o) => put(el("p", undefined, "made"), link(`Holds up: ${o.title}`, () => level(proj, o.id)))),
    time ? el("p", time, "st made") : null))] : [];

  const word = { step: "✓ Step done: ", you: "You: ", reply: "Reply: " };
  const finished = came.filter((x) => x.kind === "step" || x.kind === "report").slice(-viewRules.DONE_SHOWN).reverse(), under = new Set(finished.filter((x) => x.kind === "step" && !x.thread?.length));
  parts.done = finished.length ? [sect(`done:${id}`, side ? `Done · ${side.replace(/ steps?$/, "")}` : "Done", 0),
    fixed(`done:${id}`, [finished], () => put(el("div"), ...finished.map((x) => toldEntry(x.fresh, linked(el("span"), x.text), stamp(x.at)))))] : [];

  // an answer nobody has taken stays in sight: it was given at or after the time this has stood with the desk (or the person) since
  const held = ["desk", "you"].includes(t.turn) && t.since ? answers.filter((a) => Date.parse(a.at) / 1000 >= Math.floor(t.since)) : [], told = answers.filter((a) => !held.includes(a));
  const answered = (a) => entry(a.fresh, el("b", a.text), a.at, a.about ? el("p", a.about.slice(0, 200), "st") : null), n = told.length + (page?.older_answers ?? 0);
  const full = came.filter((x) => !under.has(x)), notes = (t.notes ?? []).map(noteNode), inFull = full.length + notes.length + (page?.older_came ?? 0);
  const decided = viewRules.decidedOf(t, true).map((x) => decidedNode(x));
  const lines = talkLines(t.project ?? proj, null, t), older = page?.older_talk ?? 0, nTalk = new Set(talk.map((x) => x.of)).size + older, open_ = talk.filter((x) => viewRules.sayWords(x)).length;
  const about = t.description || t.about, before = t.steps.filter((s) => s.done && !came.some((x) => x.kind === "step" && x.text.includes(s.name))).map((s) => s.name);
  const asks = t.sessions.filter((s) => s.state === "waits").length, sigs = (list) => list.map((x) => x.sig), nodes = (list) => list.map((x) => x.make());
  const pressedHere = t.pressed ?? [];
  parts.folded = [
    ...(held.length ? [sect(`wrote:${id}`, "What you wrote", 0), fixed(`wrote:${id}`, [held, held.map((a) => when(a.at))], () => put(el("div"), ...held.map(answered)))] : []),
    decided.length ? shutFold("decided", "What you decided on", decided.length, 0, () => nodes(decided), sigs(decided)) : null,
    n ? shutFold("answers", "Your answers", n, some(told), () => newest(`all-answers:${id}`, told.map((a) => ({ fresh: a.fresh, node: answered(a) })), page.older_answers).filter(Boolean),
      [told, open.has(`all-answers:${id}`), told.map((a) => when(a.at))]) : null,
    inFull ? shutFold("came", "What came out, in full", inFull, some(full), () => [...nodes(notes), ...newest(`all-came:${id}`, full.map((x) => ({ fresh: x.fresh, node: toldEntry(x.fresh, linked(el("span"), `${word[x.kind] ?? ""}${x.text}`), stamp(x.at),
      x.left && !NOTHING_LEFT.test(x.left) ? el("p", `Left: ${x.left}`, "st") : null, ...(x.thread ?? []).map((m) => bubble(m.you ? "You" : "Reply", m.text))) })), page?.older_came).filter(Boolean)],
      [sigs(notes), full, page?.older_came, open.has(`all-came:${id}`)]) : null,
    about || t.items?.length || before.length ? shutFold("about", "What it is, notes and issues", 0, 0, () => [about ? el("p", about, "made") : null, ...(t.items ?? []).map((x) => hung(x)),
      ...before.map((x) => el("p", `✓ ${x}`, "st made"))].filter(Boolean), [about, t.items, before]) : null,
    t.sessions.length ? shutFold("sessions", "Who worked on it", t.sessions.length, 0, () => [sessions(`ses:${id}`, t.sessions, t.steps)], [t.sessions, t.steps, open.has(`ses:${id}`), timesSaid(t.sessions)], asks ? `${asks} waits for you` : "") : null,
    nTalk ? shutFold("talks", "Talks", nTalk, some(talk), () => [...nodes(lines), older ? el("p", `${older} older: ${ON_MAC}`, "st more") : null].filter(Boolean), [sigs(lines), older], open_ ? `${open_} without a reply` : "") : null,
    ...pressedHere.map(pressRow), ...topicBox(t)];

  const jump = count ? fixed(`new:${id}`, [count, when(since), shut], () => put(el("div", undefined, "more"), link(`${count} new since you looked, ${when(since)} ↓`, () => {
    for (const key of shut) open.add(key);
    keepFolds();
    draw();
    at("list").querySelector("[data-fresh]")?.scrollIntoView({ block: "center" });
  }))) : null;
  parts.needs = [jump, t.wait && !t.do?.includes("show-plan") ? fixed(`read:${id}`, "", () => el("p", `Read this one ${ON_MAC}.`, "fact note")) : null, ...cardsBy(t.cards).map((c) => item(c, "card", true))];
  return viewRules.PAGE_ORDER.flatMap((part) => parts[part]).filter(Boolean);
}

/** The list a line was pressed in. */
const listName = () => (at("search").value.trim() ? "Search" : place === "msgs" ? "Messages" : place === "jobs" ? "Jobs" : place === "mail" ? "Mail" : proj === ALL || topic ? "All projects" : "Projects");

/** The name of what a topic was opened from, for the way back to it. */
function overName() {
  if (over.type === "list") return listName();
  if (over.type === "link") return led?.got?.text ? headline(led.got.text).replaceAll("**", "") : "Back";
  const x = over.type === "task" ? tasks().find((t) => t.id === over.id) : (over.type === "card" ? data.cards : over.type === "fin" ? data.fin : data.msgs).find((y) => y.id === over.id);
  return !x ? "Back" : over.type === "card" ? cardName(x) : x.title || headline(x.text);
}

/** What is open below the first level, with the way up: a card's own page, a topic, a line, or All projects. */
function inside() {
  const l = proj === ALL ? null : lineAt(proj), name = proj === ALL ? "All projects" : l?.name ?? "Projects";
  const from = history.state?.from && placeName(history.state.from); // null: come to from the list, or from outside
  if (leaf?.type === "link") {
    const got = led?.name === leaf.id ? led.got : null, card = got?.state === "open" && data.cards.find((c) => c.id === got.id);
    if (card) shown = card.id;
    const going = card && held.find((h) => h.card.id === card.id && h.what === "answer"); // answered here, and still to be sent
    return [bar(from ?? name), going ? fixed(`going:${going.n}`, "", () => put(el("section", undefined, "card"), el("h3", going.name), saidBy("You answered: ", going.words), el("p", "Not sent yet.", "st"))) : card ? node(card, "card") : !got || got.state === "open" ? empty("Looking for that card…") : fixed(`link:${leaf.id}`, [got, got.waits && waits()], () => linkNode(got))];
  }
  if (leaf?.type === "job") return [bar(from ?? "Jobs"), ...jobPage(leaf.id)];
  if (leaf?.type === "mailpage") return [bar(from ?? "Mail"), ...mailPage(leaf.id)];
  if (leaf?.type === "settings") return [bar(from ?? "Projects"), ...settingsPage()];
  if (leaf?.type === "talk") return [bar(from ?? (topic ? topicOf(proj, topic)?.title ?? name : place === "msgs" && proj === null ? "Messages" : name)), ...talkPage(leaf.id)];
  if (leaf?.row) return rowNodes(rowNow(), up);
  if (leaf) {
    const list = leaf.type === "card" ? data.cards : leaf.type === "fin" ? data.fin : data.msgs, x = list.find((y) => y.id === leaf.id);
    const to = proj === null ? (at("search").value.trim() ? "Search" : place === "msgs" ? "Messages" : place === "jobs" ? "Jobs" : "Projects") : topic ? topicOf(proj, topic)?.title ?? name : name;
    if (x) shown = x.id;
    return [bar(from ?? to), x ? node(x, leaf.type) : empty("That one is gone from the list.")];
  }
  const t = topic && topicOf(proj, topic);
  if (t) return [bar(from ?? (over ? overName() : name)), ...topicView(t)];
  const top = from || over ? [bar(from ?? overName())] : wide.matches ? (news().length ? [bar("")] : []) : [bar("Projects")];
  return proj === ALL || !l ? [...top, ...allProjects()] : [...top, ...projectView(l)];
}

/** With two sides: the first level, and at the right what is open there; before anything is, the first card, else All projects. */
function sides() {
  if (place === "jobs") return [jobsList(leaf?.type === "job" ? leaf.id : null), leaf || over || proj !== null ? inside() : [empty("Press a job to read it here.")]];
  if (proj !== null || leaf) return [firstLevel(proj), inside()];
  const out = () => level(ALL, null, null, true);
  auto = true;
  // a row that was worked in stays where it is, also at its end or on a card that went
  if (self && !phoneViews.shape() && (Object.keys(self.done).length || self.skipped.length) && (first === "end" || self.ids.includes(first))) return [firstLevel(ALL), [...unusedAnswers(), ...rowNodes(rowNow(), out, "All projects")]];
  const card = unheld().find((c) => c.id === first && !later(c)) ?? groups(needs().filter((c) => !c.waiting))[0]?.[1][0];
  if (!card || phoneViews.shape()) { auto = false; return [firstLevel(ALL), [...(news().length ? [bar("")] : []), ...allProjects()]]; }
  if (card.id !== first) [first, pickedAt, self] = [card.id, Date.now(), rowFrom({ at: "all" }, card.id).row ?? null]; // it stays, whatever comes to stand above it
  if (self) return [firstLevel(ALL), [...unusedAnswers(), ...rowNodes(rowNow(), out, "All projects")]];
  shown = card.id;
  return [firstLevel(ALL), [...unusedAnswers(), bar("All projects", out), node(card, "card")]];
}

/** Messages: the person's answers that nothing came back to are one line with their number. */
function msgs() {
  const sent = (data.ask?.pressed ?? []).filter(going_).map(pressRow); // asked in the box and not at the Mac yet, or not answered into the picture yet
  if (!data.msgs.length) return sent.length ? sent : [empty("Nothing was said yet.")];
  const said = data.msgs.map((m) => (lookedAt[m.talk] ? { ...m, read: lookedAt[m.talk] } : m)); // a talk opened here loses its dot before the Mac has taken that in
  const list = sorted("msgs", viewRules.talkHeads(said)), quiet = list.filter(viewRules.quietAnswer), line = (m) => item(m, "msgs");
  const rest = list.filter((m) => !viewRules.quietAnswer(m)), old = (m) => Date.now() - Date.parse(m.at) > 7 * 86400000;
  return [...sent, sect("msgs", "What was said", 0, sorter("msgs")), ...foldLine("answers", "Your answers", quiet.length, "", () => capped("answers", quiet, line)),
    ...rest.filter((m) => !old(m)).map(line), ...foldLine("older", "Older than a week", rest.filter(old).length, "", () => capped("older", rest.filter(old), line))];
}

function results(q) {
  const hit = (...words) => words.flat().filter(Boolean).join(" ").toLowerCase().includes(q);
  for (const c of data.cards) if (c.plan && plans[c.id] === undefined) fetchPlan(c.id);
  const seen = unheld().filter((c) => !c.private);
  const is = (c) => hit(c.title, c.text, c.project, c.summary, plans[c.id]);
  const named = (p) => p.project ?? "No project";
  const topicsFound = projects().flatMap((p) => p.topics.filter((t) => !t.private && hit(t.title, t.line)).map((t) => ({ p, t })));
  const groups = [
    ["Projects", lines().filter((l) => hit(l.name)), (l) => projectLine(l)],
    ["Topics", topicsFound, ({ p, t }) => fixed(`found:${t.id}`, [t.title, named(p), viewRules.listed(t)], () => put(button(undefined, () => level(p.project ?? "", t.id), "row"),
      el("span", "●", `mark ${viewRules.listed(t)}`), put(el("span", t.title, "t"), el("span", `${named(p)} · ${STANDS[viewRules.listed(t)]}`, "sub"))))],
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
  if (!groups.length) return [empty(`Nothing with "${q}". Of a project's or a topic's talks only the newest 20 are here: the Mac has all.`)];
  return [chips, ...groups.filter(([name]) => !kind || kind === name).flatMap(([name, list, make]) => [sect(`found:${name}`, name, list.length), ...(name === "Tasks" ? capped("found", list, make) : list.map(make))])];
}

async function fetchPlan(id) {
  if (fetchPlan.going.has(id)) return;
  fetchPlan.going.add(id);
  try {
    const r = await fetch(`/plan/${encodeURIComponent(id)}`, { signal: AbortSignal.timeout(LIMIT) });
    plans[id] = r.ok ? (await r.json()).plan : null;
    if (!mayRead().has(id)) delete plans[id]; // it turned private on the way
  } catch {
    plans[id] = null;
  }
  fetchPlan.going.delete(id);
  draw();
}
fetchPlan.going = new Set();
/** Whose texts may be here by the newest list: an open plan's, one that was decided on, a topic's note. */
const mayRead = () => new Set([...data.cards.filter((c) => c.plan).map((c) => c.id), ...projects().flatMap((p) => p.topics).flatMap((t) => [...(t.decided ?? []), ...(t.notes ?? [])].map((x) => x.id))]);
/** What turned private, or is gone, goes from this page's memory too. */
function forget() {
  const may = mayRead();
  for (const id of Object.keys(plans)) if (!may.has(id)) delete plans[id];
}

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
  if (LOCAL) {
    at("age").className = shut.length ? "shut" : "";
    at("age").textContent = shut.length ? LOCAL.since(when(shut[0].at)) : LOCAL.now;
    return;
  }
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

/** The words on top, and on Messages the chat and its box. Needs nothing from /waiting. */
function frame() {
  const q = at("search").value.trim(), messages = place === "msgs" && !q && !leaf && !over;
  at("find").hidden = Boolean(leaf || over) || mailShown(); // a card's own page has the way back and nothing above to type in; the search doesn't search mail
  at("chat").hidden = at("adding").hidden = !messages || !!LOCAL;
  drawChat();
  taskBox();
  const unopened = viewRules.boxNew((data?.msgs ?? []).map((m) => (lookedAt[m.talk] ? { ...m, read: lookedAt[m.talk] } : m))); // replies to the box not opened yet
  const words = at("words"), n = data ? number() : 0, asks = (talk?.sent ?? []).filter((m) => m.state === "asks").length + unopened;
  const runs = jobList(), jobs = runs && runs.line !== "none", failed = runs?.parts.find((p) => p.key === "failed")?.rows.length ?? 0;
  const mails = data?.mail, sig = JSON.stringify([place, n, asks, Boolean(q), jobs, failed, mails]);
  if (words.dataset.sig === sig) return;
  words.dataset.sig = sig;
  const word = (id, name, number, soft) => put(button(name, () => {
    place = id;
    if (id === "mail") { mail.failed = false; mailLoad(); }
    level(null, null, null, true); // also to Messages: Back would go up a level that doesn't show there
  }, place === id && !q ? "on" : ""), count(number, soft));
  words.replaceChildren(word("turn", "Projects", n), word("msgs", "Messages", asks));
  if (mails) words.append(word("mail", "Mail", mails.n, true)); // grey: mail isn't counted in "Needs you"
  if (jobs || place === "jobs") words.append(word("jobs", "Jobs", failed));
  if (failed) words.lastChild.querySelector(".n").classList.add("bad");
}

// a card that came by itself takes no tap for a moment, so the second half of a double tap touches nothing
document.addEventListener("click", (e) => {
  if (Date.now() < deaf && e.target.closest(deafAll ? "#list" : ".card, .rowbar .turn")) { e.stopPropagation(); e.preventDefault(); }
}, true);

function draw() {
  at("gear").hidden = Boolean(LOCAL) || !data;
  if (data) phoneViews.fresh(data);
  if (leaf?.type === "job") place = "jobs"; // also after a reload, so Back comes to the list
  if (leaf?.type === "mailpage") place = "mail";
  if (!mailShown() && (mail.got || mail.loading || mail.failed)) mailDrop();
  frame();
  if (!data) return;
  keepPlans();
  age();
  const q = at("search").value.trim().toLowerCase();
  // what is gone is left: a topic or a line of the list. A card's own page stays and says so, so nothing moves under a finger.
  if (!leaf && !rising) {
    const had = [proj, topic];
    if (topic && !topicOf(proj, topic)) topic = over = null;
    if (proj !== null && proj !== ALL && !lineAt(proj)) [proj, topic, over] = [null, null, null];
    if ((had[0] !== proj || had[1] !== topic) && history.state?.depth) rewind(levels(proj, topic, null), history.state.depth); // or Back goes up to what is gone
  }
  const split = wide.matches && place !== "msgs" && place !== "mail" && !q;
  document.body.classList.toggle("wide", split);
  document.body.classList.toggle("old", Boolean(asOf()));
  shown = null;
  auto = false;
  const [items, side] = split ? sides() : [leaf || over ? inside() : q ? results(q) : place === "msgs" ? msgs() : proj !== null ? inside() : place === "jobs" ? jobsList(null) : place === "mail" ? mailList() : [...(news().length ? [bar("")] : []), ...firstLevel(null)], []];
  if (gone) {
    items.unshift(fixed(`gone:${gone.id}`, gone, () => put(el("div", undefined, "card"), el("p", "That card was closed meanwhile. What you had typed:"), el("p", gone.words, "words"),
      link("Forget it", () => { gone = null; draw(); }))));
  }
  const active = document.activeElement, field = active?.dataset?.k, caret = field ? [active.selectionStart, active.selectionEnd] : null;
  show("left", items);
  show("side", side);
  for (const a of at("list").querySelectorAll("a.web")) if (a.leads && !a.leads()) a.replaceWith(a.textContent); // gone or private since: a message that didn't change is kept as it was drawn
  const barred = Boolean(document.querySelector(".rowbar")), under = barred ? null : strip(); // in a row it stands under the row's bar
  at("held").replaceChildren(...(under?.childNodes.length ? [under] : []));
  document.body.classList.toggle("holding", Boolean(under?.childNodes.length));
  const here = over || !q && !leaf && place === "turn", opened = here && topic ? topicOf(proj, topic) : null, page = here && !topic && proj && projects().find((p) => p.project === proj);
  if (opened) markSeen(opened);
  if (page?.id && (page.new || !page.since && boxOf(proj)?.quick.length)) {
    if (wasOn?.id !== page.id || page.new) wasOn = { id: page.id, since: page.since };
    markSeen(page, page);
  } else if (!page && !leaf) wasOn = null;
  if (leaf?.type !== "talk") readNew = null;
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

// A card's link is this address with the card's name after `#`. The Mac's names never come here: of each card there is what `called` in core/road.py makes
// of its name, which this page works out from the address too. The server says what became of that card; one that is open is drawn as any other.
let followed = history.state ? "" : location.hash.slice(1); // a page that is at a level already stays there
let led = null; // the last one asked about: {name, got}
async function look(name) {
  if (name.includes("/")) return (led = { name, got: { state: "gone", kind: name.split("/")[0] } }).got; // a place that isn't here: nothing to ask
  const r = await fetch(`/card/${encodeURIComponent(name)}`, { signal: AbortSignal.timeout(LIMIT) });
  if (!r.ok && r.status !== 404) throw new Error();
  led = { name, got: r.ok ? await r.json() : { state: "gone" } };
  return r.ok ? led.got : null;
}
async function follow() {
  const address = followed;
  followed = "";
  if (!address) return;
  history.replaceState({ root: true }, "", location.pathname); // followed once: coming back here doesn't do it again, and the same link pressed again does
  await goTo_(address, true);
}

/** What an address leads to: `talk/…`, `topic/…`, `project/…`, `decision/…`, `card/…`, or a card's name alone, as links made before this have it.
 *  `fresh`: from outside. A link pressed on the page is a step, so Back comes to where it was pressed. */
async function goTo_(address, fresh) {
  let key = "";
  try { key = decodeURIComponent(address); } catch {} // a broken `%`
  if (!key) return;
  const [, kind, named] = /^(talk|topic|project|decision|card)\/(.+)$/.exec(key) ?? [];
  const from = [proj, topic, leaf?.id];
  const go = (p, t, c) => {
    if (fresh) { place = "turn"; at("search").value = ""; phoneViews.clear(); }
    level(p, t, c, fresh);
  };
  if (kind === "talk") { const t = talkAt(named); if (t) return go(t.key ?? ALL, null, { id: named, type: "talk" }); }
  if (kind === "topic") { const p = projects().find((p) => p.topics.some((t) => t.id === named)); if (p) return go(p.project ?? "", named); }
  if (kind === "project" && lineAt(named)) return go(named, null, null);
  let name = null;
  if (!kind || kind === "card") {
    try {
      name = named ?? Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(key))).slice(0, 8), (b) => b.toString(16).padStart(2, "0")).join("");
      if (!(await look(name).catch(() => null))) {
        if (data.cards.some((c) => c.id === name)) led = { name, got: { state: "open", id: name } };
        else if (!kind) name = null;
      }
    } catch { name = null; }
  }
  if (fresh ? leaf || topic || proj !== null && proj !== ALL : proj !== from[0] || topic !== from[1] || leaf?.id !== from[2]) return; // something was opened meanwhile
  if (!name && !kind && fresh) return toItsProject(key.split(":")[0]);
  const id = name ?? `${kind ?? "card"}/${named ?? ""}`;
  if (!name) look(id); // nothing to ask: it only says that the place isn't here
  go(ALL, null, { id, type: "link" });
}

// a link to this page, pressed on it, is followed here: no second page, and Back comes back
document.addEventListener("click", (e) => {
  const a = e.target.closest?.("a");
  if (!a?.href?.startsWith(`${location.origin}/#`) || rising) return;
  e.preventDefault();
  goTo_(a.href.slice(a.href.indexOf("#") + 1), false);
});

/** With a Mac of before this, or no reply: the link's name starts with its project, so All projects opens with that project's cards all shown. */
function toItsProject(project) {
  if (place !== "turn" || !needs().some((c) => c.project === project)) return;
  most.set("needs:all", Infinity); // past the first five too
  phoneViews.clear();
  if (!needs().some((c) => c.project === project && !c.waiting)) place = "msgs"; // all of them wait for a reply: they are talks, and Messages has them
  level(ALL, null, null, true);
}

/** The card of a link that isn't open any more, or isn't here. */
function linkNode(x) {
  const out = el("section", undefined, "card");
  if (x.kind === "decision") return put(out, el("h3", "A decision"), el("p", LOCAL ? "Decisions are read in Overview." : "Decisions are read on the Mac. Open this link there.", "st"));
  if (x.kind && x.kind !== "card") return put(out, el("h3", `That ${x.kind} isn't here`), el("p", LOCAL?.gone ?? "It may be private, gone, or not sent to the phone. The same link on the Mac says which.", "st"));
  if (x.state === "gone") {
    return put(out, el("h3", "That card isn't here"), el("p", LOCAL?.gone ?? "It may be private, or so new that the Mac hasn't sent it yet, or from before this phone was switched on. The same link on the Mac says which."));
  }
  put(out, byLine(x, projectOf(x)), x.topic ? topicLink(x.topic, { id: leaf.id, type: "link" }) : null, ...cardWords(x.text));
  if (x.state === "closed") return put(out, el("p", "It was closed without your answer: nobody needs one any more.", "st"));
  return put(out, x.answer ? saidBy("You answered: ", x.answer) : el("p", `You answered it. Your words are ${ON_MAC}.`, "words"), x.waits ? el("p", waits(), "st wait") : null);
}

// a link pressed while the page is open here changes only what is after the `#`
addEventListener("hashchange", () => {
  if (history.state) return; // Back, past one
  followed = location.hash.slice(1);
  if (data) follow();
});

async function load() {
  if (busy) return;
  const before = sends;
  try {
    const now = await readList("/waiting", AbortSignal.timeout(LIMIT));
    if (!now || sends !== before) return; // a press went out meanwhile; this list is from before it
    arrived(now);
    keepTyped(now);
    carryTyped(now);
    const waited = data && waiting();
    data = now;
    lost = false;
    dropPlans();
    forget();
    for (const [key, p] of signs) if (p.ok && p.ok <= before) signs.delete(key);
    for (const [id, p] of presses) if (p.ok && p.ok <= before) presses.delete(id); // done, and this list has it
    if (followed) follow();
    else if (leaf?.type === "link" || led) look(leaf?.type === "link" ? leaf.id : led.name).then(draw, () => {}); // also while something lies over it: its card may turn private
    if ([kept(), waits()].includes(at("said").textContent) && waited && !waiting()) quieted(); // the Mac took it
    draw();
    // the tasks are being read, and there are none yet or they are old: look again soon rather than in twenty seconds
    const got = data.tasks;
    if (got?.reading && !again && Date.now() / 1000 - (got.at ?? 0) > 120) again = setTimeout(() => { again = null; load(); }, 2000);
  } catch {
    if (!busy) {
      lost = true;
      draw(); // a night may have passed: what is due by now is told from the old list too
      at("age").className = "shut";
      at("age").textContent = LOCAL?.lost ?? "Can't reach it now. Is Tailscale on? What is shown may be old.";
    }
  }
}

at("search").oninput = () => { kind = ""; first = null; draw(); };
// folded while words were being typed in the card that opened by itself: it keeps the screen, on a page of its own
wide.addEventListener("change", () => {
  const typing = !wide.matches && place === "turn" && proj === null && !leaf && shown && Object.entries(drafts).some(([k, v]) => k.includes(shown) && v.trim());
  if (typing) level(ALL, null, { id: shown, type: "card" }, true);
  else draw();
});
const refresh = () => { if (!document.hidden) { if (data?.machines.some(away)) draw(); load(); loadTalk(); if (mailShown() && !mail.waiting) mailLoad(); } };
at("gear").onclick = () => { if (leaf?.type !== "settings") level(ALL, null, { id: "settings", type: "settings" }); else up(); };
at("refresh").onclick = async () => {
  const b = at("refresh");
  b.disabled = true;
  b.textContent = "Reading…";
  await Promise.all([load(), loadTalk()]);
  b.disabled = false;
  b.textContent = "Refresh";
};
document.addEventListener("visibilitychange", refresh);
setInterval(refresh, 20000);
setInterval(() => { if (!document.hidden && underWay()) load(); }, 5000); // a reply shows within seconds
frame();
load();
loadTalk();
