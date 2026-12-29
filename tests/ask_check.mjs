// The page a person answers questions on, in a real headless browser at a phone's and a laptop's width:
// the real server (`ask/`) with made-up questions, behind a small proxy that can cut the connection. Two browser contexts are two devices.
// Not a test_ file, for the reason in page_check.mjs. By hand after a change to the page: node --test tests/ask_check.mjs
// SHOTS=FOLDER also saves pictures of the page there.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createServer, request } from "node:http";
import { tmpdir } from "node:os";
import { after, before, beforeEach, describe, test } from "node:test";
import { browser, goesWithMe, myTurn } from "./browser.mjs";

const CHROME = browser(), PHONE = 390, LAPTOP = 1280, PORT = 20000 + (process.pid % 20000);
const LINE = "This link doesn't work any more. Ask Alex for a new one.";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const q = JSON.stringify;
let done, chrome, profile, socket, ids = 0, folder, page, link, proxy, cut = new Set(), losing = false;
const replies = new Map(), errors = [];

// --- the page's server, and the wire to it -------------------------------------

async function serve() {
  page = spawn("python3", [new URL("../ask/made_up_page.py", import.meta.url).pathname, folder, String(PORT)], { stdio: ["ignore", "pipe", "inherit"] });
  link = await new Promise((r) => page.stdout.once("data", (d) => r(new URL(String(d).trim()))));
}

/** Each device has its own way in: /cut-able by name. `losing`: what is sent arrives, but its reply doesn't. */
const wire = createServer((req, res) => {
  const device = req.headers["user-agent"];
  if (cut.has(device)) return req.socket.destroy();
  const on = request({ port: PORT, host: "127.0.0.1", path: req.url, method: req.method, headers: req.headers }, (r) => {
    if (losing && req.method === "POST") {
      r.resume();
      return req.socket.destroy();
    }
    res.writeHead(r.statusCode, r.headers);
    r.pipe(res);
  });
  on.on("error", () => res.destroy());
  req.pipe(on);
});

const answers = () => JSON.parse(readFileSync(`${folder}/out/answers.json`, "utf8"));
const pictures = () => readdirSync(`${folder}/out/pictures`).filter((n) => !n.startsWith("."));

// --- the browser ----------------------------------------------------------------

function call(method, params = {}, sessionId) {
  return new Promise((resolve, reject) => {
    replies.set(++ids, { resolve, reject });
    socket.send(JSON.stringify({ id: ids, method, params, sessionId }));
  });
}

/** One device: a browser context of its own, so its storage too. */
async function device(name, width, hash = link.hash) {
  const { browserContextId } = await call("Target.createBrowserContext");
  const { targetId } = await call("Target.createTarget", { url: "about:blank", browserContextId });
  const { sessionId } = await call("Target.attachToTarget", { targetId, flatten: true });
  const send = (method, params) => call(method, params, sessionId);
  await send("Runtime.enable");
  await send("Page.enable");
  await send("Emulation.setUserAgentOverride", { userAgent: name });
  await send("Emulation.setDeviceMetricsOverride", { width, height: 844, deviceScaleFactor: 1, mobile: width < 600 });
  const js = async (code) => {
    const out = await send("Runtime.evaluate", { expression: code, returnByValue: true, awaitPromise: true });
    if (out.exceptionDetails) throw new Error(out.exceptionDetails.exception?.description ?? out.exceptionDetails.text);
    return out.result.value;
  };
  const d = { name, send, js,
    until: async (code, ms = 12000) => {
      for (const end = Date.now() + ms; Date.now() < end; await sleep(40)) if (await js(code)) return;
      throw new Error(`${name}: never true: ${code}\nit shows: ${await js("document.body.innerText")}`);
    },
    sees: (words, ms) => d.until(`document.body.innerText.includes(${q(words)})`, ms),
    text: () => js("document.getElementById('main').innerText"),
    press: (label) => js(`(() => { const b = [...document.querySelectorAll("button")].find((b) => b.innerText.trim().startsWith(${q(label)}) || b.getAttribute("aria-label") === ${q(label)});
      if (!b || b.disabled) throw new Error("no button to press: " + ${q(label)}); b.click(); })()`),
    type: async (words) => { // as a keyboard does it
      await js("(() => { const t = document.getElementById('words'); t.focus(); t.setSelectionRange(t.value.length, t.value.length); })()");
      await send("Input.insertText", { text: words });
    },
    words: () => js("document.getElementById('words')?.value"),
    back: () => js("dispatchEvent(new Event('focus'))"),
    open: async (to = hash) => {
      await send("Page.navigate", { url: "about:blank" });
      await send("Page.navigate", { url: `http://127.0.0.1:${wire.address().port}${link.pathname}${to}` });
      await d.until("document.readyState === 'complete' && document.getElementById('main') && !document.body.innerText.includes('One moment')");
    },
    choose: async (...files) => {
      const { root } = await send("DOM.getDocument");
      const { nodeId } = await send("DOM.querySelector", { nodeId: root.nodeId, selector: "input[type=file]" });
      await send("DOM.setFileInputFiles", { files, nodeId });
    },
    shot: async (name) => {
      if (!process.env.SHOTS) return;
      const { data } = await send("Page.captureScreenshot", { captureBeyondViewport: true });
      mkdirSync(process.env.SHOTS, { recursive: true });
      writeFileSync(`${process.env.SHOTS}/${name}.png`, Buffer.from(data, "base64"));
    },
    close: () => call("Target.disposeBrowserContext", { browserContextId }) };
  await d.open();
  return d;
}

// --- A photo as a phone makes it: a JPEG with the camera's name, how it was held, and where it was taken ----------------------------------------

function exif(maker, { held, late }) {
  const place = (n) => [n, 1, 30, 1, 1234, 100]; // degrees, minutes, seconds, each as a fraction
  const b = Buffer.alloc(400);
  let at = 8;
  const put = late ? [(v, o) => b.writeUInt16LE(v, o), (v, o) => b.writeUInt32LE(v, o)] : [(v, o) => b.writeUInt16BE(v, o), (v, o) => b.writeUInt32BE(v, o)];
  b.write(late ? "II" : "MM", 0);
  put[0](42, 2);
  put[1](8, 4);
  const entry = (tag, type, count, value, short) => { put[0](tag, at); put[0](type, at + 2); put[1](count, at + 4); typeof value === "string" ? b.write(value, at + 8) : put[short ? 0 : 1](value, at + 8); at += 12; };
  put[0](3, at); at += 2;
  entry(0x10f, 2, maker.length + 1, 200);
  entry(0x112, 3, 1, held, true);
  entry(0x8825, 4, 1, 100);
  b.write(maker, 200);
  at = 100;
  put[0](4, at); at += 2;
  entry(1, 2, 2, "N"); entry(2, 5, 3, 240); entry(3, 2, 2, "W"); entry(4, 5, 3, 270);
  for (const [o, n] of [[240, 38], [270, 90]]) place(n).forEach((v, i) => put[1](v, o + 4 * i));
  const body = Buffer.concat([Buffer.from("Exif\0\0"), b]), head = Buffer.from([0xff, 0xe1, 0, 0]);
  head.writeUInt16BE(body.length + 2, 2);
  return Buffer.concat([head, body]);
}

/** Drawn by the browser: 3000 x 1500, red on the left, blue on the right. */
async function photo(d, maker, how) {
  const plain = Buffer.from(await d.js(`(() => { const c = document.createElement("canvas"); c.width = 3000; c.height = 1500; const x = c.getContext("2d");
    x.fillStyle = "red"; x.fillRect(0, 0, 1500, 1500); x.fillStyle = "blue"; x.fillRect(1500, 0, 1500, 1500); return c.toDataURL("image/jpeg").split(",")[1]; })()`), "base64");
  const file = `${folder}/${maker}.jpg`;
  writeFileSync(file, Buffer.concat([plain.subarray(0, 2), exif(maker, how), plain.subarray(2)]));
  return file;
}

const looks = (d, name) => d.js(`(async () => { const i = new Image(); i.src = URL.createObjectURL(new Blob([Uint8Array.from(atob("${readFileSync(`${folder}/out/pictures/${name}`).toString("base64")}"), (c) => c.charCodeAt(0))])); await i.decode();
  const c = document.createElement("canvas"); c.width = i.naturalWidth; c.height = i.naturalHeight; const x = c.getContext("2d"); x.drawImage(i, 0, 0);
  const at = (a, b) => { const [r, , bl] = x.getImageData(a, b, 1, 1).data; return r > bl ? "red" : "blue"; };
  return [c.width, c.height, at(10, 10), at(c.width - 10, c.height - 10)]; })()`);

before(async () => {
  if (!CHROME) return;
  done = await myTurn();
  profile = mkdtempSync(`${tmpdir()}/ask-check-`);
  goesWithMe(profile);
  await new Promise((r) => wire.listen(0, "127.0.0.1", r));
  chrome = spawn(CHROME, ["--headless", "--no-first-run", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "about:blank"], { stdio: ["ignore", "ignore", "pipe"] });
  const at = await new Promise((r) => { let all = ""; chrome.stderr.on("data", (d) => { const m = /listening on (ws:\S+)/.exec((all += d)); if (m) r(m[1]); }); });
  socket = new WebSocket(at);
  await new Promise((r) => (socket.onopen = r));
  socket.onmessage = ({ data }) => {
    const m = JSON.parse(data), one = replies.get(m.id);
    if (one) replies.delete(m.id), m.error ? one.reject(new Error(m.error.message)) : one.resolve(m.result);
    else if (m.method === "Runtime.exceptionThrown") errors.push(m.params.exceptionDetails.exception?.description ?? m.params.exceptionDetails.text);
  };
});

let devices = [];
const phone = async () => (devices.push(await device("phone", PHONE)), devices.at(-1));
const laptop = async () => (devices.push(await device("laptop", LAPTOP)), devices.at(-1));

async function clear() {
  for (const d of devices) await d.close();
  devices = [];
  if (page) await new Promise((r) => (page.once("exit", r), page.kill()));
  page = null;
  if (folder) rmSync(folder, { recursive: true, force: true });
}

beforeEach(async () => {
  if (!CHROME) return;
  await clear();
  cut = new Set();
  losing = false;
  folder = mkdtempSync(`${tmpdir()}/ask-page-`);
  goesWithMe(folder);
  await serve();
});

after(async () => {
  if (!CHROME) return;
  await clear();
  socket.close();
  await new Promise((r) => (chrome.once("exit", r), chrome.kill()));
  wire.closeAllConnections();
  wire.close();
  rmSync(profile, { recursive: true, force: true });
  await done();
});

describe("her page", { skip: !CHROME && "no headless browser" }, () => {
  test("the list as in the mock-up, at both widths, with every word as text", async () => {
    for (const d of [await phone(), await laptop()]) {
      const text = await d.text();
      for (const words of ["Hi Sam", "Alex has some questions for you.", "0 of 4 answered", "The garden", "The party", "Which fence should we order?", "Or in your own words",
        "Why we ask: The shop holds both until Friday.", "Anything Sam's cousin <b>can't</b> eat", "Only Alex gets your answers. Nothing here changes your garden. This link is just for you."]) assert.ok(text.includes(words), words);
      assert.equal(await d.js("document.querySelectorAll('#main b').length"), 0);
      assert.ok(await d.js("document.documentElement.scrollWidth <= innerWidth"), "it scrolls sideways");
      assert.deepEqual(await d.js("[...document.querySelectorAll('.links a')].map((a) => [a.href, a.target, a.rel])"),
        [["https://example.com/fences", "_blank", "noopener noreferrer"], ["https://example.com/plan", "_blank", "noopener noreferrer"]]);
      assert.equal(await d.js("Math.min(...[...document.querySelectorAll('.opt, .btn, .head')].map((b) => b.getBoundingClientRect().height)) >= 44"), true);
      await d.shot(`list-${d.name}`);
      await d.press("Anything Sam");
      await d.sees("“<b>Nuts & milk</b>” is on last year's list.");
    }
  });

  test("opening has its own arrow and answering has its own tick", async () => {
    const p = await phone();
    assert.deepEqual(await p.js("(() => { const b = document.getElementById('q-a2'); return [b.getAttribute('aria-expanded'), b.getAttribute('aria-controls'), b.querySelector('.arrow')?.className, b.querySelector('.mark').textContent]; })()"),
      ["false", null, "arrow closed", ""]);
    await p.press("Photo of the corner");
    assert.deepEqual(await p.js("(() => { const b = document.getElementById('q-a2'); return [b.getAttribute('aria-expanded'), b.getAttribute('aria-controls'), b.querySelector('.arrow')?.className, document.getElementById('q-body-a2').getAttribute('role')]; })()"),
      ["true", "q-body-a2", "arrow open", "region"]);
    await p.press("Which fence");
    await p.press("The oak one");
    await p.press("Send this answer");
    await p.until("document.querySelector('#q-a1 .mark').textContent === '✓'");
    assert.deepEqual(await p.js("(() => { const m = document.querySelector('#q-a1 .mark'); return [document.querySelector('#q-a1 .arrow').textContent, m.getAttribute('role'), m.getAttribute('aria-label')]; })()"),
      ["", "img", "Answered"]);
    const { nodes } = await p.send("Accessibility.getFullAXTree");
    const heads = nodes.filter((n) => n.role?.value === "button" && n.properties?.some((x) => x.name === "expanded")).map((n) => n.name.value);
    assert.deepEqual(heads.map((n) => n.includes("Answered")), [true, false, false, false], heads.join(" | "));
  });

  test("an answer half typed stays when its question is closed and opened with the keyboard, and has no tick", async () => {
    const p = await phone();
    await p.type("the oak");
    const enter = async () => {
      await p.js("document.getElementById('q-a1').focus()");
      for (const type of ["keyDown", "keyUp"]) await p.send("Input.dispatchKeyEvent", { type, key: "Enter", code: "Enter", windowsVirtualKeyCode: 13, ...(type === "keyDown" ? { text: "\r" } : {}) });
      return p.js("(() => { const b = document.getElementById('q-a1'); return [document.activeElement === b, b.getAttribute('aria-expanded'), getComputedStyle(b.querySelector('.mark')).display, b.innerText.includes('Kept, not sent yet: the oak')]; })()");
    };
    assert.deepEqual(await enter(), [true, "false", "none", true]);
    await p.shot("half-phone");
    assert.deepEqual(await enter(), [true, "true", "none", false]);
    assert.equal(await p.words(), "the oak");
    await p.press("Send this answer");
    await p.until("document.querySelector('#q-a1 .mark').textContent === '✓'");
    await p.shot("sent-phone");
    await enter();
    await p.shot("sent-open-phone");
    await (await laptop()).shot("sent-laptop");
  });

  test("a draft typed on the phone is there on the laptop, and an answer is what she sent", async () => {
    const p = await phone(), l = await laptop();
    await p.type("the oak one, ");
    await p.type("if it fits");
    await p.sees("Kept, not sent yet");
    assert.equal(answers().a1.sent, null);
    await l.back();
    await l.until("document.getElementById('words').value === 'the oak one, if it fits'");
    await l.press("The oak one");
    await l.sees("Kept, not sent yet");
    await l.press("Send this answer");
    await l.sees("1 of 4 answered");
    await l.sees("Can you send a photo"); // the next one is open
    assert.deepEqual([answers().a1.sent.choice, answers().a1.sent.words], ["The oak one", "the oak one, if it fits"]);
    await p.back();
    await p.sees("1 of 4 answered");
    await p.type("!");
    await p.sees("Kept, not sent yet");
    assert.equal(answers().a1.sent.words, "the oak one, if it fits"); // changing it isn't sending it
    await p.shot("changed-phone");
    assert.equal(await p.js("document.querySelector('#q-a1 .mark.warn') !== null"), true);
    await p.press("Send the change");
    await p.until("document.querySelector('#q-a1 .mark.ok')");
    assert.equal(answers().a1.sent.words, "the oak one, if it fits!");
  });

  test("the box isn't drawn anew while she types", async () => {
    const p = await phone();
    await p.js("(document.getElementById('words').mine = 1)");
    for (const w of ["one ", "two ", "three"]) { await p.type(w); await p.sees("Kept, not sent yet"); await sleep(300); }
    assert.equal(await p.js("document.getElementById('words').mine === 1 && document.activeElement.id === 'words'"), true);
    assert.equal(answers().a1.words, "one two three");
  });

  test("typed with the connection cut: it says so, keeps it over a closed page, and sends it when it is back", async () => {
    const p = await phone();
    cut.add("phone");
    await p.type("typed in a tunnel");
    await p.sees("Not saved yet: no connection. It goes by itself when you're back.");
    await p.sees("No connection. What you typed is not saved yet.");
    await p.shot("cut-phone");
    await p.press("Send this answer");
    await p.sees("Not sent yet: no connection.");
    cut.clear();
    await p.until("document.body.innerText.includes('1 of 4 answered')"); // by itself, nothing pressed
    assert.equal(answers().a1.sent.words, "typed in a tunnel");
    cut.add("phone");
    await p.type("and one more");
    await p.sees("Not saved yet");
    cut.clear();
    await p.open(); // closed and opened again before it got through
    await p.until("document.body.innerText.includes('Kept, not sent yet')");
    assert.equal(answers().a2.words, "and one more");
  });

  test("changed on both: the newer one is shown, the other is not lost and nothing is written over", async () => {
    const p = await phone(), l = await laptop();
    cut.add("laptop");
    await l.type("from the laptop");
    await l.press("Send this answer");
    await p.type("from the phone");
    await p.sees("Kept, not sent yet");
    cut.clear();
    await l.back();
    await l.sees("You changed this on another device too.");
    await l.sees("On this device you had: ");
    await l.shot("both-laptop");
    assert.equal(await l.words(), "from the phone");
    assert.deepEqual([answers().a1.words, answers().a1.sent], ["from the phone", null]); // and the laptop's Send didn't send the phone's words
    await l.open();
    await l.sees("On this device you had: ");
    await l.press("Use what I had here");
    await l.sees("Kept, not sent yet");
    assert.equal(answers().a1.words, "from the laptop");
    assert.ok(!(await l.text()).includes("another device"));
  });

  test("changed on both a second time before she picked: neither of hers is lost", async () => {
    const p = await phone(), l = await laptop();
    cut.add("laptop");
    await l.type("my first");
    await p.type("phone one");
    await p.sees("Kept, not sent yet");
    cut.clear();
    await l.sees("On this device you had: ");
    cut.add("laptop");
    await l.type(" my second");
    await p.type(" phone two");
    await p.until("document.body.innerText.includes('Kept, not sent yet')");
    for (const end = Date.now() + 8000; answers().a1.words !== "phone one phone two" && Date.now() < end; ) await sleep(50);
    cut.clear();
    await l.until("document.getElementById('words').value === 'phone one phone two'");
    const had = await l.js("document.querySelector('.other q').textContent");
    assert.ok(had.includes("my first") && had.includes("my second"), had);
  });

  test("a reply that gets lost is no second device", async () => {
    const p = await phone();
    losing = true;
    await p.type("one");
    await p.sees("Not saved yet");
    await p.type(" two");
    losing = false;
    await p.sees("Kept, not sent yet");
    assert.ok(!(await p.text()).includes("another device"));
    assert.equal(answers().a1.words, "one two");
  });

  test("without the key or with an old one: the one line, also while the page is open", async () => {
    const p = await phone();
    for (const hash of ["", "#", "#wrong", "#<b>x</b>"]) {
      await p.open(hash);
      await p.sees(LINE);
      assert.equal(await p.text(), LINE);
    }
    await p.shot("old-link-phone");
    await p.open(link.hash);
    await p.sees("Hi Sam");
    writeFileSync(`${folder}/in/key`, "0".repeat(64));
    await p.type("x");
    await p.sees(LINE);
    assert.equal(await p.text(), LINE);
  });

  test("a photo from an iPhone and one from an Android phone arrive the right way up, smaller, without their place", async () => {
    const p = await phone(), l = await laptop();
    const files = [await photo(p, "Apple", { held: 6, late: false }), await photo(p, "samsung", { held: 1, late: true })];
    for (const f of files) assert.ok(readFileSync(f).includes("Exif"));
    await p.choose(files[0]);
    await p.until("document.querySelectorAll('.pic img').length === 1 && document.body.innerText.includes('Kept, not sent yet')");
    await p.choose(files[1]);
    await p.until("document.querySelectorAll('.pic img').length === 2 && document.body.innerText.includes('Kept, not sent yet')");
    const names = answers().a1.pics.map((n) => `${n}.jpg`);
    assert.deepEqual(names.toSorted(), pictures().toSorted());
    for (const n of names) for (const word of ["Exif", "Apple", "samsung", "GPS"]) assert.ok(!readFileSync(`${folder}/out/pictures/${n}`).includes(word), word);
    assert.deepEqual(await looks(p, names[0]), [1000, 2000, "red", "blue"]); // held upright: the browser turned it
    assert.deepEqual(await looks(p, names[1]), [2000, 1000, "red", "blue"]);
    await l.back();
    await l.until("[...document.querySelectorAll('.pic img')].filter((i) => i.naturalWidth > 0).length === 2");
    await l.shot("pictures-laptop");
    await l.press("Remove picture 1");
    await l.until("document.querySelectorAll('.pic img').length === 1 && document.body.innerText.includes('Kept, not sent yet')");
    assert.deepEqual(pictures(), [names[1]]);
    await l.press("Send this answer");
    await l.sees("1 picture");
    assert.equal(answers().a1.sent.pics.length, 1);
  });

  test("a picture added without a connection goes when it is back; what is none is said; five at most", async () => {
    const p = await phone(), one = await photo(p, "Apple", { held: 1, late: false });
    cut.add("phone");
    await p.choose(one);
    await p.sees("Picture not saved yet: no connection.");
    await p.sees("Keep this page open.");
    cut.clear();
    await p.sees("Kept, not sent yet");
    assert.equal(pictures().length, 1);
    writeFileSync(`${folder}/no.heic`, "not a picture");
    await p.choose(`${folder}/no.heic`);
    await p.sees("That file can't be opened as a picture here.");
    await p.choose(one, one, one, one, one);
    await p.sees("5 pictures at most.");
    for (const end = Date.now() + 8000; pictures().length < 5 && Date.now() < end; ) await sleep(50);
    assert.equal(answers().a1.pics.length, 5);
  });

  test("no error on the page in all of this", () => assert.deepEqual(errors, []));
});
