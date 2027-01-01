// The page for the browsers on this Mac, as the phone's own files draw it with core/page.local.js before them: only a card's buttons send, an answer, a plan's
// answers and notes, and put off. Whatever else is pressed on it, nothing is sent. And how a browser gets its key. The page runs on a stand-in for a document (page_fixture.mjs). Made-up words only.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import { createContext, runInContext } from "node:vm";
import { open } from "./mail_harness.mjs";
import { topics } from "./needs_fixture.mjs";
import { LIST, Node, core, phone } from "./page_fixture.mjs";

const CODE = "c".repeat(43), KEY = "k".repeat(43), tick = async () => { for (let i = 0; i < 20; i++) await new Promise((r) => setImmediate(r)); };

/** A browser that comes to the page: what it kept, the address it came by, and what the server says to it. */
async function comes({ kept = {}, hash = "", reply = () => [200, {}] } = {}) {
  const asked = [], store = { ...kept }, ids = new Map(), body = new Node("body"), location = { hash, pathname: "/", reloads: 0, reload() { this.reloads++; } }, replaced = [];
  const script = Object.assign(new Node("script"), { dataset: { then: "/delta.js /page.js" } });
  const context = createContext({ location, localStorage: { getItem: (k) => store[k] ?? null, setItem: (k, v) => { store[k] = v; }, removeItem: (k) => { delete store[k]; } },
    history: { replaceState(state, _, to) { replaced.push([state, to]); location.hash = ""; } },
    document: { currentScript: script, body, createElement: (t) => new Node(t), getElementById: (i) => ids.get(i) ?? ids.set(i, new Node("div")).get(i) },
    fetch: async (url, how = {}) => { asked.push([url, how.method ?? "GET", how.headers ?? {}, how.body ?? null, location.hash]); const [status, given] = reply(url, how); return { ok: status === 200, status, json: async () => given }; } });
  runInContext(core("page.local.js"), context);
  await tick();
  return { asked, store, location, replaced, context, says: ids.get("left")?.textContent ?? "", loads: body.children.map((s) => [s.src, s.async]) };
}

test("a code is out of the address before anything is asked, and is traded for the key once", async () => {
  const b = await comes({ hash: `#open/${CODE}`, reply: () => [200, { key: KEY }] });
  assert.deepEqual(b.replaced, [[null, "/"]]);
  assert.deepEqual(b.asked.map(([url, how, , body, hash]) => [url, how, body, hash]), [["/key", "POST", JSON.stringify({ code: CODE }), ""]]);
  assert.equal(b.store["gi-key"], KEY);
  assert.deepEqual(b.loads, [["/delta.js", false], ["/page.js", false]]);
  await b.context.fetch("/waiting", { headers: { "X-Gi-Have": "x" } });
  assert.deepEqual({ ...b.asked.at(-1)[2] }, { "X-Gi-Have": "x", "X-Gi-Key": KEY });
});

test("without a key, or with a code that is used up, nothing is loaded and it says what to do", async () => {
  const first = await comes();
  assert.deepEqual([first.asked, first.loads], [[], []]);
  assert.match(first.says, /hasn't been here before.*Open in the browser/);
  for (const kept of [{}, { "gi-key": KEY }]) {
    const late = await comes({ kept, hash: `#open/${CODE}`, reply: () => [401, { key: null }] });
    assert.deepEqual(late.loads, []);
    assert.match(late.says, /didn't work.*Press “Open in the browser” there again/);
  }
  const odd = await comes({ hash: "#open/x" });
  assert.deepEqual([odd.replaced, odd.asked], [[[null, "/"]], []]);
});

test("a browser that has a key comes in by itself, and one that was forgotten loses it and starts anew", async () => {
  const b = await comes({ kept: { "gi-key": KEY }, reply: () => [401, {}] });
  assert.equal(b.loads.length, 2);
  await b.context.fetch("/waiting");
  assert.deepEqual([b.store, b.location.reloads], [{}, 1]);
});

const bare = (x) => JSON.parse(JSON.stringify(x, (k, v) => (k === "buttons" || k === "do" ? undefined : v))); // as core/local_page.py sends it
const local = async (change = () => {}, strip = bare) => {
  const list = JSON.parse(JSON.stringify(LIST));
  change(list);
  const flag = /globalThis\.giLocal = \{[\s\S]*?\n {2}\};/.exec(core("page.local.js"))[0];
  return phone({ before: flag, list: strip(list) });
};

test("a card without buttons shows its choices as a list, a plan its parts and choices, and both say where to answer", async () => {
  const p = await local();
  const words = (code) => p.nodes(p.run(code)).filter((n) => !["SECTION", "DIV", "UL"].includes(n.tagName)).map((n) => n.textContent);
  const card = p.nodes(p.run("card('c1')"));
  assert.deepEqual(card.filter((n) => n.tagName === "LI").map((n) => n.textContent), ["Blue", "Green"]);
  assert.deepEqual(card.filter((n) => ["BUTTON", "TEXTAREA", "INPUT"].includes(n.tagName)).map((n) => n.textContent).filter((t) => !t.startsWith("Topic: ")), []);
  assert.ok(words("card('c1')").includes("Answer this one in Overview."));
  p.run("fetchPlan('c2')");
  await p.settle();
  const plan = p.nodes(p.run("card('c2')")), buttons = plan.filter((n) => n.tagName === "BUTTON");
  assert.deepEqual(buttons.map((b) => [b.textContent, !!b.disabled]), [["1The wall ▾", false], ["2The floor ▾", false], ["redrecommended", true], ["blue", true]]);
  assert.ok(!plan.some((n) => n.tagName === "TEXTAREA"));
  assert.ok(words("card('c2')").includes("Answer this one in Overview."));
  assert.doesNotMatch(words("card('c2')").join("\n"), /Approve|Or change the plan/);
});

test("a private card is there and says nothing", async () => {
  const p = await local((d) => { d.cards = [{ id: "c9", rec: true, private: true, machine: "mac", at: d.cards[0].at, until: 0 }]; });
  assert.match(p.run("card('c9')").textContent, /A private cardIts words aren't on this page. Open Overview to read and answer it.$/);
});

test("whatever is pressed on it, also were all buttons sent along, only an answer and put off are sent", async () => {
  for (const strip of [bare, (x) => x]) {
    const p = await local((d) => {
      d.fin = [{ id: "f1", at: d.cards[0].at, kind: "report", private: false, project: "paint", text: "It is up", title: "It is up", left: null, pressed: [], replied: false, thread: [{ you: true, text: "Is it?", none: "no reply" }], buttons: { show: [{ id: "box", box: "What isn't right?" }, { id: "not-right", label: "Not right" }] } }];
      Object.assign(d.projects[0].topics[0], { page: { ...d.projects[0].topics[0].page, talk: [{ of: "w1", at: d.cards[0].at, text: "Which screws?", state: "none", reply: "" }] } });
      const asked = { at: d.cards[0].at, text: "How many cups?", box: true, state: "none", project: null }; // from the phone's box on Messages, and nobody answered
      d.msgs = [{ ...asked, id: "m1", talk: "m1", kind: "say", you: true, private: false, came: null }];
      d.ask = { id: "b1", quick: [{ ...asked, of: "m1", reply: "" }], pressed: [] };
      d.projects[0].topics[0].page.talk.push({ of: "w2", at: d.cards[0].at, text: "Can it start?", state: "done", reply: "Yes.", needs: "go" });
    }, strip);
    assert.deepEqual(p.take(), [["GET", "/waiting", {}, null]]); // no messages to an agent either
    const places = ["card('c1')", "card('c2')", "node(data.fin[0], 'fin').make()", "topicNodes()", "projectNodes()", "allProjects().map((i) => i.make())", "firstLevel(null).map((i) => i.make())", "talkPage('w1').map((i) => i.make())", "talkPage('w2').map((i) => i.make())", "msgs().map((i) => i.make())", "talkPage('m1').map((i) => i.make())"];
    p.run("fetchPlan('c2')");
    await p.settle();
    let pressed = 0;
    for (const place of places) {
      for (let i = 0; ; i++) {
        p.run("pickedAt = 0; movedAt = 0");
        const b = p.nodes(p.run(place)).filter((n) => n.tagName === "BUTTON" && !n.disabled)[i];
        if (!b) break;
        b.onclick();
        pressed++;
      }
    }
    p.run("release(); markSeen(projects()[0].topics[0]); for (const k of signs.keys()) sendSign(k)");
    await p.settle();
    assert.ok(pressed > 8, String(pressed));
    const sends = p.take().filter(([how]) => how !== "GET");
    for (const [how, url, , body] of sends) {
      assert.deepEqual([how, url], ["POST", "/answer"]);
      const given = JSON.parse(body);
      assert.ok(["answer", "snooze"].includes(given.do), given.do);
      assert.match(given.press, /^[0-9a-f]{24}$/);
    }
    if (strip === bare) assert.deepEqual(sends, []);
    assert.doesNotMatch(places.map((x) => p.nodes(p.run(x)).map((n) => n.textContent).join("\n")).join("\n"), /on the Mac|Send again|Edit views|Copy link/);
  }
});

// as core/local_page.py gives a card: the buttons for what may be pressed, and no other
const kept = (x) => {
  const list = bare(x);
  list.cards.forEach((c, i) => {
    const all = x.cards[i].buttons?.show;
    if (all) c.buttons = { show: all.filter((b) => b.box || ["answer", "send", "change"].includes(b.id) || b.id === "off" && b.ask), more: [], say: "" };
  });
  return list;
};

test("an answer waits for Undo, goes with a name of its own, and put off goes the same way", async () => {
  const p = await local(undefined, kept);
  await p.press("card('c1')", "Green");
  assert.deepEqual(p.take().filter(([how]) => how !== "GET"), []); // ten seconds for Undo
  p.run("release()");
  await p.settle();
  const [[how, url, headers, body]] = p.take().filter(([how]) => how !== "GET");
  assert.deepEqual([how, url, headers["Content-Type"]], ["POST", "/answer", "application/json"]);
  const { press, ...given } = JSON.parse(body);
  assert.deepEqual(given, { id: "c1", words: "Green", do: "answer" });
  assert.match(press, /^[0-9a-f]{24}$/);
  assert.ok(!p.nodes(p.run("card('c1')")).some((n) => /Answer this one in Overview/.test(n.textContent)));
});

test("a plan with buttons can be answered part by part", async () => {
  const p = await local(undefined, kept);
  p.run("fetchPlan('c2')");
  await p.settle();
  const plan = p.nodes(p.run("card('c2')")), words = plan.filter((n) => n.tagName === "BUTTON").map((n) => n.textContent);
  assert.ok(["+ note", "Change", "Approve"].every((w) => words.includes(w)), words.join());
  assert.deepEqual(plan.filter((n) => n.tagName === "BUTTON" && /^(red|blue)/.test(n.textContent)).map((n) => !!n.disabled), [false, false]);
});

test("on top it says what it is, and from when once the topics can't be read anew", async () => {
  const p = await local(), age = () => p.run('at("age").textContent');
  assert.equal(age(), "This Mac, just now. Only this computer can open this page.");
  p.run("data.machines[0].at = new Date(Date.now() - 600000).toISOString(); age()");
  assert.match(age(), /^This Mac\. What is shown is from .+: it can't be read anew now\.$/);
});

// --- the two buttons in Overview ---

const SET = "/h/.config/gi/settings.json";
async function overview(settings, reply = { code: 0, stdout: "Opened in your browser.\n", stderr: "" }) {
  const p = await open(async (cmd, args) => (args[0] === "local-page" ? reply : { code: 0, stdout: args[0] === "projects-at-a-glance" ? JSON.stringify(topics) : "[]", stderr: "" }), "topics", { files: { [SET]: JSON.stringify(settings) } });
  await p.settle();
  return { ...p, ran: () => globalThis.fake.ran.filter(([, a]) => a[0] === "local-page") };
}

test("Overview has its two buttons only with the setting and without a server", async () => {
  for (const settings of [{}, { local_page: "yes" }, { local_page: true, hub: "x" }, { local_page: true, server: null }]) {
    const p = await overview(settings);
    assert.ok(!p.ids().includes("browser-open") && !/In your browser/.test(p.text()), JSON.stringify(settings));
  }
  const p = await overview({ local_page: true });
  p.click("browser-open");
  await p.settle();
  assert.match(p.text(), /Opened in your browser\./);
  p.click("browser-forget");
  await p.settle();
  assert.deepEqual(p.ran(), [["/h/.local/bin/task-session", ["local-page", "open"]], ["/h/.local/bin/task-session", ["local-page", "forget"]]]);
});

test("why it can't be opened is said under the buttons", async () => {
  const p = await overview({ local_page: true }, { code: 1, stdout: "", stderr: "task-session: another program on this Mac has port 8737\n" });
  p.click("browser-open");
  await p.settle();
  assert.match(p.text(), /another program on this Mac has port 8737/);
});

test("on the page a card and a topic's result say when, date and time", async () => {
  const list = JSON.parse(JSON.stringify(LIST)), STAMP = /Dec 20, \d{1,2}:00 [AP]M/;
  list.projects[0].topics[0].page.came = [{ id: "x1", kind: "report", text: "The frame is up.", left: "", at: LIST.cards[0].at, thread: [] }];
  const p = await phone({ list });
  assert.match(p.run(`card("c1")`).textContent, STAMP);
  assert.match(p.nodes(p.run(`topicNodes()`)).map((n) => n.textContent).find((t) => t.startsWith("The frame is up.")) ?? "", STAMP);
});
