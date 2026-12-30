// First on the page for this Mac's own browsers (core/local_page.py), before the phone's own scripts, which draw it. Overview opens it with a code after the
// `#`: that is taken out of the address at once and traded for this browser's key. Without a key nothing else is loaded: the page only says how to get one.
"use strict";
(() => {
  const KEPT = "gi-key", start = document.currentScript, plain = globalThis.fetch.bind(globalThis);
  const code = /^#open\/([\w-]{43})$/.exec(location.hash)?.[1];
  if (location.hash.startsWith("#open/")) history.replaceState(null, "", location.pathname);

  // what page.js says and leaves out here: with this there, only the buttons of a card send anything, and only those the server gave
  globalThis.giLocal = {
    now: "This Mac, just now. Only this computer can open this page.", since: (when) => `This Mac. What is shown is from ${when}: it can't be read anew now.`,
    lost: "Can't reach Overview's page now. What is shown may be old. Is it still on in the settings?",
    only: "Answer this one in Overview.", saved: "Saved.", buttons: ["answer", "send", "change", "off"], hidden: "Its words aren't on this page. Open Overview to read and answer it.",
    gone: "It may be private, or gone. Overview says which.",
  };

  globalThis.fetch = async (url, how = {}) => {
    const r = await plain(url, { ...how, headers: { ...how.headers, "X-Gi-Key": localStorage.getItem(KEPT) ?? "" } });
    if (r.status === 401) { // forgotten, from Overview: nothing it had stays on the screen
      localStorage.removeItem(KEPT);
      location.reload();
    }
    return r;
  };

  function first() {
    const card = document.createElement("section"), head = document.createElement("h3"), words = document.createElement("p");
    card.className = "card";
    head.textContent = code ? "That didn't work" : "This browser hasn't been here before";
    words.textContent = code ? "The way in from Overview is good for one minute, and once. Press “Open in the browser” there again." : "Open the page once from Overview: press “Open in the browser” there, under the projects. After that this browser may come back by itself.";
    card.append(head, words);
    for (const id of ["top", "find", "words", "adding"]) document.getElementById(id).hidden = true;
    document.getElementById("left").append(card);
  }

  (async () => {
    if (code) {
      const r = await plain("/key", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ code }) }).catch(() => null);
      const key = r?.ok ? (await r.json()).key : null;
      if (key) localStorage.setItem(KEPT, key);
      else return first(); // also if it has a key: who pressed the button hears that it didn't work
    }
    if (!localStorage.getItem(KEPT)) return first();
    for (const src of start.dataset.then.split(" ")) {
      const next = document.createElement("script");
      next.src = src;
      next.async = false; // in their order
      document.body.append(next);
    }
  })();
})();
