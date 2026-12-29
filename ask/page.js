"use strict";
// Every word that comes from outside goes in as text (`el` appends strings), never as markup.
const KEY = /^#[\w-]{1,100}$/.test(location.hash) ? location.hash.slice(1) : "";
const BASE = location.origin + location.pathname.replace(/\/+$/, ""); // it may be served under a path
const MOST = 5, SIDE = 2000; // pictures to an answer; pixels of a picture's longer side
const main = document.getElementById("main"), off = document.createElement("p"), urls = new Map();
let about = null, Q = [], open = null, offline = false, busy = false, gone = false, again = 0, soon = 0;
off.className = "off";
off.setAttribute("role", "status");

const el = (tag, set = {}, ...inside) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(set)) k.startsWith("on") ? e.addEventListener(k.slice(2), v) : e.setAttribute(k, v);
  e.append(...inside.filter((x) => x != null && x !== ""));
  return e;
};

// --- the server ---------------------------------------------------------------

/** -> {code, and what it said}. Code 0: it can't be reached, or it has trouble; that is worth another try. */
async function call(path, body, wait = 20000) {
  const stop = new AbortController(), timer = setTimeout(() => stop.abort(), wait);
  try {
    const r = await fetch(BASE + path, { method: body ? "POST" : "GET", body, headers: { "X-Ask-Key": KEY }, signal: stop.signal, keepalive: typeof body === "string" });
    if (r.status >= 500 || r.status === 429) throw new Error("trouble");
    const got = r.headers.get("Content-Type") === "image/jpeg" ? { blob: await r.blob() } : await r.json();
    offline = false;
    if (r.status === 403) leave(got.text);
    return { ...got, code: r.status };
  } catch {
    offline = true;
    return { code: 0 };
  } finally {
    clearTimeout(timer);
  }
}

function leave(words) {
  gone = true;
  main.replaceChildren(el("p", {}, words));
}

// --- an answer: `base` is what the server had last, `tried` what was sent without a reply yet, `choice` and `words` what is on the screen

const same = (a, b) => a.choice === b.choice && a.words === b.words;
const dirty = (q) => !same(q, q.base) || q.drop.length > 0;
const pics = (q) => [...q.pics.filter((n) => !q.drop.includes(n)), ...q.wait.map((w) => w.name)];
const has = (q) => q.choice !== null || q.words.trim() !== "" || pics(q).length > 0;
const sent = (q) => q.sent !== null && same(q, q.sent) && !q.send && pics(q).join() === q.sent.pics.join();
const due = (q) => !q.stuck && (q.wait.length > 0 || q.send || dirty(q));
const said = (a, n) => [a.choice, a.words.trim(), n ? `${n} ${n > 1 ? "pictures" : "picture"}` : ""].filter(Boolean).join(" · ");

/** What isn't on the server yet stays in this browser too, so a closed page loses no words. */
function store(q) {
  const { base, tried, choice, words, send, other } = q;
  try {
    if (dirty(q) || send || other) localStorage.setItem(`ask-${q.id}`, JSON.stringify({ base, tried, choice, words, send, other }));
    else localStorage.removeItem(`ask-${q.id}`);
    q.stored = true;
  } catch {
    q.stored = false;
  }
}

/** Take over what the server has. Words typed here are kept unless they are the older ones; then they are shown beside the newer (`other`). */
function take(q, now) {
  q.base = q.tried.find((t) => same(t, now)) ?? q.base; // our own, also when the reply to it got lost
  const { choice, words } = now, typed = !same(q, q.base), shown = { choice: q.choice, words: q.words };
  if (!same(q, now) && !same(q.base, now) && (typed || q.send)) {
    if (q.other) shown.words = [q.other.words, shown.words].filter(Boolean).join("\n"); // a second time, before they picked: both are kept
    Object.assign(q, { other: { ...shown }, send: false, choice, words });
  } else if (!typed) Object.assign(q, { choice, words });
  if (!same(q, shown)) q.turn += 1;
  Object.assign(q, { base: { choice, words }, v: now.v, sent: now.sent, pics: now.pics, drop: q.drop.filter((n) => now.pics.includes(n)) });
  store(q);
}

/** Send one thing of this question. -> did it get through? */
async function step(q) {
  let r;
  if (q.wait.length) {
    const { name, blob } = q.wait[0];
    r = await call(`/picture/${q.id}/${name}/${q.v}`, blob, 180000);
    if (r.code && r.code !== 409) {
      if (q.wait.some((w) => w.name === name)) q.wait = q.wait.filter((w) => w.name !== name);
      else if (r.code === 200) q.drop.push(name); // taken away while it was on its way
      if (r.code !== 200) q.note = r.text;
    }
  } else {
    const { id, v, choice, words, drop, send } = q;
    q.tried.push({ choice, words });
    store(q);
    r = await call("/keep", JSON.stringify({ id, v, choice, words, drop, send }));
    if (r.code === 200 && send) {
      q.send = false;
      q.done = true;
    } else if (r.code && !r.now) Object.assign(q, { stuck: true, send: false, note: r.text });
  }
  if (r.now) {
    take(q, r.now);
    q.tried = [];
  }
  return r.code !== 0 && !gone;
}

/** Send all there is to send, one after the other; without a connection, again in five seconds. */
async function pump() {
  clearTimeout(again);
  clearTimeout(soon);
  if (busy || gone) return;
  busy = true;
  for (let q; (q = Q.find(due)); ) {
    const before = look(q), through = await step(q);
    if (!through) break;
    if (q.done) {
      q.done = false;
      if (open === q.id) open = (Q.slice(Q.indexOf(q)).find((x) => !x.sent) ?? Q.find((x) => !x.sent))?.id ?? null;
      draw();
      main.querySelector("[data-open]")?.scrollIntoView({ block: "nearest" });
    } else if (look(q) !== before) draw();
    else tell();
  }
  busy = false;
  if (gone) return;
  tell();
  if (offline || Q.some(due)) again = setTimeout(back, 5000);
}

/** Read it all again: when the page opens, and when they come back to it. */
async function refresh() {
  if (gone) return;
  const r = await call("/mine");
  if (gone) return;
  if (r.code !== 200) {
    if (!about) main.replaceChildren(el("p", {}, "The questions can't be reached right now. This page tries again by itself."));
    clearTimeout(again);
    again = setTimeout(back, 5000);
    return tell();
  }
  const first = !about, before = Q.map(look).join();
  about = { for: r.for, from: r.from, note: r.note };
  Q = r.questions.map(({ answer, ...asked }) => {
    let q = Q.find((x) => x.id === asked.id);
    if (q) {
      Object.assign(q, asked);
      if (answer.v >= q.v) take(q, answer); // else it left the server before our last change got there
      return q;
    }
    const blank = { choice: null, words: "" };
    q = { ...asked, ...blank, base: blank, tried: [], send: false, other: null, v: 0, sent: null, pics: [], drop: [], wait: [], turn: 0, note: "", stuck: false, stored: true };
    try {
      Object.assign(q, JSON.parse(localStorage.getItem(`ask-${q.id}`)));
    } catch {} // nothing readable kept here
    take(q, answer);
    return q;
  });
  if (first) open = Q.find((q) => !q.sent)?.id ?? null;
  if (first || Q.map(look).join() !== before) draw();
  pump();
}

// --- the screen ---------------------------------------------------------------

/** What the page must be drawn anew for. What they are typing isn't in it: a drawn box would take the keyboard away. */
const look = (q) => JSON.stringify([q.id, q.group, q.title, q.text, q.choices, q.why, q.links, q.turn, q.other, q.sent, pics(q)]);

const LATER = "It goes by itself when you're back.";

function state(q) {
  if (q.note) return ["warn", q.note];
  if (q.wait.length) return offline ? ["warn", `Picture not saved yet: no connection. ${LATER} Keep this page open.`] : ["", "Adding the picture…"];
  if (q.send) return offline ? ["warn", `Not sent yet: no connection. ${LATER}`] : ["", "Sending…"];
  if (dirty(q)) return offline ? ["warn", `Not saved yet: no connection. ${LATER}${q.stored ? "" : " Keep this page open."}`] : ["", "Saving…"];
  if (sent(q)) return ["", "Sent"];
  return ["", has(q) ? "Kept, not sent yet" : ""];
}

const kindOf = (q) => (q.other ? "warn" : sent(q) ? "ok" : has(q) ? "warn" : "");

/** The words about saving, and whether Send can be pressed: nothing is drawn anew. */
function tell() {
  if (gone) return;
  const waits = Q.filter(due).length, words = offline ? (waits ? "No connection. What you typed is not saved yet." : "No connection.") : "";
  if (off.textContent !== words) off.textContent = words;
  const q = Q.find((x) => x.id === open), kept = document.getElementById("kept");
  if (!q || !kept) return;
  const [kind, line] = state(q);
  if (kept.textContent !== line) kept.textContent = line;
  kept.className = `kept ${kind}`;
  const ok = kindOf(q) === "ok", mark = document.getElementById(`q-${q.id}`).querySelector(".mark");
  mark.className = `mark ${kindOf(q)}`;
  mark.textContent = ok ? "✓" : "";
  document.getElementById("send").disabled = !has(q) || sent(q) || q.send;
}

function changed(q, now) {
  Object.assign(q, { note: "", stuck: false, send: false });
  store(q);
  tell();
  clearTimeout(soon);
  soon = setTimeout(pump, now ? 0 : 700);
}

/** Smaller, and as a new JPEG: only what can be seen goes into it, not where it was taken. */
async function small(file) {
  const img = new Image(), url = URL.createObjectURL(file);
  try {
    img.src = url;
    await img.decode();
    const by = Math.min(1, SIDE / Math.max(img.naturalWidth, img.naturalHeight));
    const c = el("canvas", { width: Math.max(1, Math.round(img.naturalWidth * by)), height: Math.max(1, Math.round(img.naturalHeight * by)) }), on = c.getContext("2d");
    on.fillStyle = "#fff"; // a JPEG has no see-through parts
    on.fillRect(0, 0, c.width, c.height);
    on.drawImage(img, 0, 0, c.width, c.height);
    const blob = await new Promise((done) => c.toBlob(done, "image/jpeg", 0.85));
    if (blob?.type !== "image/jpeg") throw new Error("no picture");
    return blob;
  } finally {
    URL.revokeObjectURL(url);
  }
}

async function add(q, files) {
  let note = "";
  for (const file of files) {
    if (pics(q).length >= MOST) {
      note = `${MOST} pictures at most.`;
      break;
    }
    try {
      const blob = await small(file), name = [...crypto.getRandomValues(new Uint8Array(16))].map((b) => b.toString(16).padStart(2, "0")).join("");
      urls.set(name, URL.createObjectURL(blob));
      q.wait.push({ name, blob });
    } catch {
      note = "That file can't be opened as a picture here. A screenshot of it works.";
    }
  }
  changed(q, true);
  q.note = note;
  draw();
}

function remove(q, name) {
  if (q.wait.some((w) => w.name === name)) q.wait = q.wait.filter((w) => w.name !== name);
  else q.drop.push(name);
  changed(q, true);
  draw();
}

function picture(q, name, n) {
  const img = el("img", { alt: `Your picture ${n + 1}` });
  if (urls.has(name)) img.src = urls.get(name);
  else call(`/picture/${name}`, undefined, 180000).then((r) => {
    if (!r.blob) return;
    if (!urls.has(name)) urls.set(name, URL.createObjectURL(r.blob));
    img.src = urls.get(name);
  });
  return el("div", { class: "pic" }, img, el("button", { "aria-label": `Remove picture ${n + 1}`, onclick: () => remove(q, name) }, "×"));
}

function choose(q, set) {
  Object.assign(q, set);
  changed(q, true);
}

function other(q) {
  const done = (set) => {
    q.other = null;
    choose(q, set);
    draw();
  };
  return el("div", { class: "other" }, el("p", {}, "You changed this on another device too. That one is newer, so you see it here. On this device you had: ", el("q", {}, said(q.other, 0) || "nothing")),
    el("div", { class: "row" }, el("button", { class: "btn", onclick: () => done(q.other) }, "Use what I had here"), el("button", { class: "btn", onclick: () => done({}) }, "Keep the newer one")));
}

function body(q) {
  const options = q.choices.map((c) => el("button", { class: "opt", "aria-pressed": q.choice === c, onclick() {
    choose(q, { choice: q.choice === c ? null : c });
    options.forEach((b, i) => b.setAttribute("aria-pressed", q.choice === q.choices[i]));
  } }, c));
  const words = el("textarea", { id: "words", maxlength: 4000, oninput() {
    q.words = words.value.replace(/[\x00-\x08\x0b-\x1f\x7f-\x9f]/g, "");
    changed(q);
  } });
  words.value = q.words;
  const file = el("input", { type: "file", accept: "image/*", multiple: "", hidden: "", onchange() {
    add(q, [...file.files]);
    file.value = "";
  } });
  return el("div", { class: "body" }, q.other && other(q), el("p", {}, q.text),
    q.links.length ? el("div", { class: "links" }, ...q.links.map(([w, u]) => el("a", { href: u, target: "_blank", rel: "noopener noreferrer" }, `${w} ↗`))) : "",
    ...options, el("label", { for: "words" }, options.length ? "Or in your own words" : "In your own words"), words, el("div", { class: "pics" }, ...pics(q).map((n, i) => picture(q, n, i))), file,
    el("div", { class: "row" }, el("button", { id: "send", class: "btn go", onclick() {
      changed(q, true);
      q.send = true;
      store(q);
      tell();
    } }, q.sent ? "Send the change" : "Send this answer"), el("button", { class: "btn", onclick: () => file.click() }, "Add a picture"), el("span", { id: "kept", class: "kept", role: "status" })),
    q.why && el("p", { class: "why" }, `Why we ask: ${q.why}`));
}

function draw() {
  if (gone) return;
  const n = Q.filter((q) => q.sent).length, bar = el("i"), was = document.activeElement?.id, at = document.activeElement?.selectionStart;
  bar.style.width = `${Q.length ? (100 * n) / Q.length : 0}%`;
  document.title = `Questions for ${about.for}`;
  const out = [el("h1", {}, `Hi ${about.for}`), off];
  if (Q.length) out.push(el("p", { class: "sub" }, `${about.from} has some questions for you. Answer what you can, in any order. Stop whenever you like: it is all kept.`),
    el("div", { class: "bar" }, bar), el("p", { class: "count" }, n === Q.length ? "All answered. Thank you!" : `${n} of ${Q.length} answered`));
  else out.push(el("p", { class: "sub" }, "There are no questions right now."));
  let group = "";
  for (const q of Q) {
    if (q.group !== group) out.push(el("h2", {}, (group = q.group)));
    const here = open === q.id, ok = kindOf(q) === "ok", line = said(q, pics(q).length), bodyId = `q-body-${q.id}`;
    const small = here ? "" : q.other ? "Changed on two devices: open it to pick" : ok ? line : has(q) ? `${q.sent ? "Changed" : "Kept"}, not sent yet: ${line}` : "", kind = kindOf(q);
    out.push(el("div", { class: "q", ...(here ? { "data-open": "" } : {}) }, el("button", { id: `q-${q.id}`, class: "head", "aria-expanded": here, ...(here ? { "aria-controls": bodyId } : {}), onclick() {
      open = here ? null : q.id;
      draw();
    } }, el("span", { class: `arrow ${here ? "open" : "closed"}`, "aria-hidden": "true" }), el("span", { class: "t" }, q.title, small && el("small", { class: kind }, small)),
      el("span", { class: `mark ${kind}`, role: "img", "aria-label": "Answered" }, ok ? "✓" : "")), here ? el("div", { id: bodyId, role: "region", "aria-labelledby": `q-${q.id}` }, body(q)) : ""));
  }
  main.replaceChildren(...out, el("p", { class: "foot" }, `Only ${about.from} gets your answers. ${about.note ? `${about.note} ` : ""}This link is just for you.`));
  const back = was && document.getElementById(was);
  if (back) {
    back.focus({ preventScroll: true });
    if (at != null) back.setSelectionRange?.(at, at);
  }
  tell();
}

/** They are here again, or the connection may be. */
function back() {
  return pump().then(refresh);
}

addEventListener("online", back);
addEventListener("focus", back);
addEventListener("visibilitychange", () => (document.hidden ? pump() : back()));
addEventListener("hashchange", () => location.reload());
refresh();
