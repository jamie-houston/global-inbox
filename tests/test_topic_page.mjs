// The page of a topic: what the Mac's tab draws of it, and what its buttons run. Made-up data.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import * as lib from "../screens/task-list/lib.js";
import { filled } from "./fill.mjs";
import { open } from "./mail_harness.mjs";
import { both, cards, makeBoard, status, topics } from "./needs_fixture.mjs";

const NOW = Date.parse("2026-12-23T12:00:00-06:00");
const at = (day, hour = 9) => `2026-12-${String(day).padStart(2, "0")}T${String(hour).padStart(2, "0")}:00:00-06:00`;
const answer = (n, day) => ({ id: `a${n}`, about: `Question ${n}?`, text: `Answer ${n}`, at: at(day) });
const page = (more = {}) => ({ next: "Paint it", waits: "", answers: [], came: [], since: null, new: 0, new_at: null, ...more });

/** The made-up glance with pages on bandroom's topics. `of[name]`: that topic's page. */
function paged(of = {}, more = {}) {
  return { ...topics, answers: [], off: {}, ...more,
    projects: topics.projects.map((p) => ({ ...p, topics: p.topics.map((t) => ({ ...t, page: of[t.name] ?? page() })) })) };
}

async function tab(glance, answers = {}) {
  const now = { questions: both.questions, queue: both.queue, status, mixes: [], cards, board: makeBoard(12), messages: { me: "jordy", messages: [] }, mail: { snoozed: {} }, show: [], "projects-at-a-glance": glance, ...answers };
  globalThis.fetch = async () => { throw new Error("no server"); };
  const p = await open(async (cmd, args) => ({ code: 0, stdout: args[0] === "messages" && cmd.endsWith("/gi") ? "[]" : args[0] in now ? JSON.stringify(now[args[0]]) : "", stderr: "" }), "topics");
  await p.settle();
  return { ...p, now, ran: () => globalThis.fake.ran.map(([, a]) => a), seen: () => globalThis.fake.ran.map(([, a]) => a).filter((a) => a[0] === "topic" && a.includes("seen")).map((a) => a.at(-1)) };
}

test("under Next: what is next and what it waits for, each once, and nothing of a next step once all are done", () => {
  const view = (more, name = "paint") => lib.topicView(paged({ [name]: page(more) }), name, NOW).ahead.map((s) => s.name);
  assert.deepEqual(view({ waits: "your answer" }), ["Sand it", "Paint it", "Waits for: your answer"]);
  assert.deepEqual(view({ next: "No plan yet" }, "bare"), ["No plan yet"]);
  assert.deepEqual(view({ next: "Order the paint." }), ["Order the paint.", "Sand it", "Paint it"]);
  assert.deepEqual(view({}, "shipped"), []); // done: the line above says so
  const all = paged({ held: page({ next: "No plan yet", waits: "a week of numbers" }) });
  all.projects[0].topics.find((t) => t.name === "held").steps = [{ n: 0, name: "Plan", done: true }, { n: 1, name: "Sand it", done: true }];
  assert.deepEqual(lib.topicView(all, "held", NOW).ahead.map((s) => s.name), ["All steps done.", "Waits for: a week of numbers"]);
  Object.assign(all.projects[0].topics.find((t) => t.name === "held"), { turn: "waits", list: "blocked", line: "Waits for the fence", page: { ...page(), next: "No plan yet", waits: "waits for the fence" } });
  const held = lib.topicView(all, "held", NOW);
  assert.deepEqual([held.top.head, held.ahead.map((s) => s.name)], ["Waiting: for the fence", ["All steps done."]]); // "waits" once
  for (const p of paged().projects) for (const t of p.topics) {
    const v = lib.topicView(paged(), t.name, NOW);
    assert.ok(v.state && !JSON.stringify(v).includes("undefined"), t.name);
  }
});

test("the open step says where it is by whose turn it is, as the strip above it does", () => {
  const side = (more) => { const g = paged(); Object.assign(g.projects[0].topics.find((t) => t.name === "paint"), { sessions: [], cards: [], ...more }); return lib.topicView(g, "paint", NOW).steps.find((s) => s.mark === "●")?.side; };
  assert.equal(side({ state: "works", list: "works", turn: "runs" }), "now");
  assert.equal(side({ state: "works", list: "stopped", turn: "desk" }), "here"); // reported: nothing runs
  assert.equal(side({ state: "works", list: "needs", turn: "you" }), "here");
  assert.equal(side({ state: "stopped" }), "here"); // from an older Mac
});

test("the shut fold of its sessions says that one waits for the user", async () => {
  const p = await tab(paged());
  p.click("project-garden"); await p.settle();
  p.click("topic-at-a-dialog"); await p.settle();
  assert.match(p.text(), /▸ Who worked on it · 1 · 1 waits for you/);
  p.view.topics.show("paint", p.cx, "bandroom"); await p.settle();
  assert.doesNotMatch(p.text(), /Who worked on it.*waits for you/);
});

test("a report that leaves nothing is done on its own page; one that leaves something isn't", () => {
  const top = (left) => lib.cardTop({ said: { mine: { me: "jordy", messages: [{ id: "r1", kind: "report", at: at(12), text: "Sanded", left, from: { kind: "agent", name: "a" }, to: { kind: "agent", name: "b" } }], finished: [] }, agents: [] } }, { pick: "m:s:r1", stamp: "" });
  assert.equal(top("nothing")?.turn, "done");
  assert.equal(top(null)?.turn, "done");
  assert.equal(top("the last coat"), null);
});

test("over ten answers: the newest ten and \"N more\"", () => {
  const data = paged({ paint: page({ answers: Array.from({ length: 14 }, (_, i) => answer(i, i + 1)) }) });
  const cut = lib.topicView(data, "paint", NOW).answers;
  assert.deepEqual([cut.more, cut.list.length, cut.list[0].text, cut.list.at(-1).text], [4, 10, "Answer 4", "Answer 13"]);
  assert.deepEqual(lib.topicView(data, "paint", NOW, { all: new Set(["answers"]) }).answers.more, 0);
});

test("what came since the last look is marked, and \"Next new\" takes the newest first", () => {
  const data = paged({
    paint: page({ since: at(10), new: 2, new_at: at(12), answers: [answer(1, 5), answer(2, 11)], came: [{ id: "r1", kind: "report", text: "Sanded", left: "nothing", at: at(12) }] }),
    bare: page({ since: at(10), new: 1, new_at: at(20) }),
  });
  const v = lib.topicView(data, "paint", NOW);
  assert.deepEqual([v.news, v.answers.list.map((a) => a.fresh), v.came.list.map((x) => [x.fresh, x.left])], [2, [false, true], [[true, ""]]]);
  assert.equal(lib.topicView(data, "paint", NOW, { was: at(13) }).news, 0);
  assert.deepEqual(lib.newsList(data).map((x) => x.name), ["bare", "paint"]);
  assert.deepEqual(lib.newsList(data, () => true, "bare").map((x) => x.name), ["paint"]);
});

test("opening a topic says once that it was looked at, and \"Next new\" opens the next one", async () => {
  const p = await tab(paged({ paint: page({ since: at(10), new: 1, new_at: at(11), answers: [answer(1, 11)] }), bare: page({ since: at(10), new: 1, new_at: at(20) }),
    held: page({ since: at(10) }) }));
  assert.deepEqual(p.seen(), []); // reading marks nothing
  p.click("project-bandroom");
  p.click("fold-state:blocked:bandroom");
  p.click("topic-held");
  await p.settle();
  assert.deepEqual(p.seen(), []); // nothing new there
  p.click("news-next");
  await p.settle();
  assert.equal(p.view.topics.open, "bare");
  assert.deepEqual(p.seen(), ["bare"]);
  p.click("news-next");
  await p.settle();
  assert.equal(p.view.topics.open, "paint");
  assert.match(p.text(), /new since you looked[\s\S]*▸ Your answers · 1 · 1 new/); // folded, with its number
  assert.doesNotMatch(p.text(), /Answer 1/);
  p.click("new-here");
  assert.match(p.text(), /Answer 1/);
});

const off = { answers: [{ id: "x1", about: "Keep the latch?", text: "Yes", at: at(1), project: "bandroom", topic: null, title: "" },
  { id: "x2", about: "Which tile?", text: "Grey slate", at: "2026-10-01T09:00:00-06:00", project: "bandroom", topic: "paint", title: "paint" }],
  off: { bandroom: { reports: [{ id: "r9", text: "Counted the hinges", at: at(2) }], total: 41 } } };

test("what names no topic is folded on its project's page, each with \"Put it in a topic\"", async () => {
  const p = await tab(paged({}, off));
  p.click("project-bandroom");
  assert.match(p.text(), /On no topic · 42\. Show/);
  assert.doesNotMatch(p.text(), /Counted the hinges/);
  p.click("off-topic");
  assert.match(p.text(), /Keep the latch\? → Yes[\s\S]*Counted the hinges[\s\S]*40 older reports/);
  p.click("put-x1");
  p.click("into-bare");
  await p.settle();
  assert.deepEqual(p.ran().filter((a) => a[2] === "put"), [["topic", "--", "put", "x1", "bare"]]);
});

test("Search finds an answer of any age, which opens in its topic or by itself with its project", async () => {
  const data = paged({ paint: page({ answers: [{ id: "x2", about: "Which tile?", text: "Grey slate", at: "2026-10-01T09:00:00-06:00" }] }) }, off);
  const found = (q) => lib.search({ questions: [], queue: [], cards, failed: {}, said: {} }, q, { topics: data, now: NOW });
  assert.deepEqual(found("slate").ids.filter((i) => i.startsWith("a:")), ["a:x2"]);
  assert.deepEqual(found("latch").ids, ["a:x1"]);
  const p = await tab(data);
  p.view.sought = "latch";
  p.view.hits = null;
  p.view.open("a:x1", p.cx);
  assert.match(p.text(), /Your answer, on no topic[\s\S]*Keep the latch\?[\s\S]*Put it in a topic[\s\S]*Open on bandroom/);
  p.view.open("a:x2", p.cx);
  assert.match(p.text(), /Grey slate/);
  assert.match(p.text(), /Next\n[\s\S]*Paint it\n/);
});

test("what Jordy wrote themselves in a card's thread is never new", () => {
  const data = paged({ paint: page({ since: at(10), came: [{ id: "d1", kind: "you", text: "Why that one?", left: "", at: at(12) }] }) });
  const v = lib.topicView(data, "paint", NOW);
  assert.deepEqual([v.news, v.came.list[0].fresh], [0, false]);
});

test("\"N new\" goes to the first new thing, an answer above a new report too, and the look is of the reading shown", async () => {
  const p = await tab(paged({ paint: page({ since: at(10), new: 2, new_at: at(12), read: 1234.5, answers: [answer(1, 11)],
    came: [{ id: "r1", kind: "report", text: "Sanded", left: "", at: at(12) }] }) }));
  p.click("project-bandroom");
  p.click("row-c:q:bandroom:quote"); // its question stands there for it
  p.click("card-topic");
  await p.settle();
  assert.deepEqual(p.ran().filter((a) => a.includes("seen")), [["topic", "--until", "1234.5", "--", "seen", "paint"]]);
  p.view.render(p.cx);
  p.click("new-here"); // opens the folds that hold something new
  p.view.render(p.cx);
  globalThis.fake.scrolled = [];
  const words = (n) => (typeof n === "string" ? n : (n?.kids ?? []).map(words).join(" "));
  const find = (n) => (n?.id_ === "rows" ? n : (n?.kids ?? []).map(find).find(Boolean));
  const rows = find(p.view.render(p.cx)).kids;
  p.cx.timer.after = (_ms, f) => { f(p.cx); return { cancel() {} }; }; // it goes there in two steps
  p.click("new-here");
  const to = globalThis.fake.scrolled.at(-1);
  assert.match(words(rows[to]), /Your answers · 1/);
  assert.match(words(rows[to + 1]), /Answer 1/);
});

test("an answer just given stands under the columns, can be changed there, and is beside the steps after the next look", async () => {
  const given = (more) => paged({ paint: page({ since: at(10), answers: [answer(1, 9), answer(2, 11)], ...more }) });
  const p = await tab(given({ new: 1, new_at: at(11) }));
  p.view.topics.open = "paint";
  p.view.topics.was = { name: "paint", since: at(10) };
  p.click("fold-answers");
  assert.match(p.text(), /Your answers · 2 · 1 new[\s\S]*Answer 1[\s\S]*Answer 2/);
  assert.match(p.text(), /Change my answer/);
  p.click("change-a2");
  p.view.inputs.get("change:a2").set_value("The other one");
  p.click("change-send");
  await p.settle();
  assert.deepEqual(p.ran().filter((a) => a[2] === "change"), [["topic", "--", "change", "a2", "The other one"]]);
  p.view.topics.was = null;
  p.view.topics.data = given({ since: at(12) }); // looked at since
  assert.doesNotMatch(p.text(), /new since you looked/);
  assert.match(p.text(), /Your answers · 2\n[\s\S]*Answer 1[\s\S]*Answer 2/);
});

test("with nothing new on the other topics, the line on top says that it means those", async () => {
  const p = await tab(paged({ paint: page({ since: at(10), new: 1, new_at: at(12), answers: [answer(1, 11)] }) }));
  p.view.topics.open = "paint";
  assert.match(p.text(), /Nothing new on other topics/);
  p.view.topics.open = "dec:bandroom";
  assert.doesNotMatch(p.text(), /Nothing new/);
});

test("every new thing is shown, however many", () => {
  const data = paged({ paint: page({ since: at(3), answers: Array.from({ length: 14 }, (_, i) => answer(i, i + 4)) }) });
  assert.equal(lib.topicView(data, "paint", NOW).answers.more, 0);
});

test("a change nobody has read is a line with the button that says it was passed on", () => {
  const item = { id: "w:abc", kind: "waits", title: "Gift", text: "Gift: your change to the plan isn't read yet", project: null, under: "bandroom", needs: true,
    waits_for_reply: false, topic: "gift", note: "", took: "c9", at: at(20), actions: ["took"] };
  const c = lib.card({ questions: [], cards: filled({ ...cards, items: [item] })[0] }, "c:w:abc", null);
  assert.deepEqual([c.answers.map((a) => a.label), lib.command("took", c)], [["I've passed it on"], ["took", "c9"]]);
});

test("a plan that waits with no card is a line under what needs you, counted, whose button files the card for the Mac only", () => {
  const item = { id: "w:abc", kind: "waits", title: "Gift [x]", text: "Gift [x]", project: null, under: "bandroom", needs: true, waits_for_reply: false,
    topic: "gift", note: "71-gift", at: at(20), actions: ["plan"] };
  const data = { questions: [], cards: filled({ ...cards, items: [item] })[0] };
  assert.equal(lib.counts(data).needs, 1);
  const c = lib.card(data, "c:w:abc", null);
  assert.deepEqual([c.answers.map((a) => a.label), c.words, c.standard], [["Show me the plan"], null, []]);
  assert.deepEqual(lib.command("plan-card", c), ["ask", "bandroom", "Plan for: Gift x", "--plan", "--summary", "Read it, then say yes or what to change",
    "--file", "71-gift", "--topic", "gift"]);
});

test("that line opens in the tab, and its button runs it", async () => {
  const item = { id: "w:abc", kind: "waits", title: "Gift", text: "Gift", project: null, under: "bandroom", needs: true, waits_for_reply: false,
    topic: "gift", note: "71-gift", at: at(20), actions: ["plan"] };
  const p = await tab(paged({}, { cards: { ...cards, items: [item] } }));
  p.view.open("c:w:abc", p.cx);
  assert.match(p.text(), /Show me the plan/);
  assert.doesNotMatch(p.text(), /Discuss|Snooze/);
  p.click("a-plan-card");
  await p.settle();
  assert.equal(p.ran().filter((a) => a[0] === "ask").length, 1);
});

// --- Write in a topic, and the reply comes there ---------------------------------------------------------------------------
const said = (id, more = {}) => ({ id, text: `Words ${id}`, at: at(23), state: "done", why: "", reply: "", reply_at: null, needs: "", ...more });

test("what was written shows with its reply, what is on its way, and \"No answer came\" with Send again", () => {
  const talk = [said("s1", { reply: "It is blue.", reply_at: at(23, 10) }), said("s2", { state: "none", why: "The run failed." }), said("s3", { state: "way" })];
  const v = lib.topicView(paged({ paint: page({ talk, since: at(23, 9) }) }), "paint", NOW);
  assert.deepEqual(v.talk.map((x) => [x.reply, x.words, x.again?.slice(2) ?? null]), [["It is blue.", "", null],
    ["", "No answer came. The run failed.", ["more", "s2", "Words s2"]], ["", "On its way…", null]]);
  assert.deepEqual([v.talk[0].fresh, v.news], [true, 1]);
});

test("a reply that needs work done offers Start, on the newest only and with no session open", () => {
  const talk = [said("s1", { reply: "No.", needs: "run the tests" }), said("s2", { reply: "No.", needs: "paint it" })];
  const data = paged({ paint: page({ talk }) });
  const rows = () => lib.topicView(data, "paint", NOW).talk;
  const t = data.projects.flatMap((p) => p.topics).find((x) => x.name === "paint");
  t.sessions = [];
  assert.deepEqual(rows().map((x) => [x.needs, x.start?.slice(2) ?? null]), [["This needs work done: run the tests", null], ["This needs work done: paint it", ["start", "paint"]]]);
  t.private = true;
  assert.deepEqual(rows().map((x) => x.start), [null, null]);
  t.private = false;
  t.sessions = [{ id: "a", name: "s", role: "impl", state: "idle", step: null }];
  assert.deepEqual(rows().map((x) => x.start), [null, null]);
});

test("the box sends what was typed, keeps it if it wasn't taken, and a note opens under its line", async () => {
  const data = paged({ paint: page() });
  data.projects.flatMap((p) => p.topics).find((x) => x.name === "paint").notes = ["retro"];
  const p = await tab(data);
  p.view.topics.show("paint", p.cx);
  await p.settle();
  const input = p.view.inputs.get("say:paint");
  input.set_value("  Which colour?  ");
  p.view.topics.say("paint", p.cx);
  p.view.topics.say("paint", p.cx); // the second press finds the first on its way
  await p.settle();
  assert.deepEqual(p.ran().filter((a) => a.includes("say")), [["topic", "--", "say", "paint", "Which colour?"]]);
  assert.equal(input.value(), "");
  p.view.topics.read("paint", "retro", p.cx);
  await p.settle();
  assert.deepEqual(p.ran().filter((a) => a.includes("note")), [["topic", "--", "note", "paint", "retro"]]);
  assert.equal(p.view.topics.reading.key, "paint/retro");
  p.view.topics.read("paint", "retro", p.cx);
  assert.equal(p.view.topics.reading, null);
});

test("how a done topic can be seen: its address is pressed, and nothing else there does anything", async () => {
  const data = paged(), shipped = data.projects.flatMap((p) => p.topics).find((t) => t.name === "shipped");
  Object.assign(shipped, { signed: 0, ended: NOW / 1000, came_out: { text: "It stands.", see: "Open https://box.example/shed.html. [or](file:///tmp/x.sh)", at: NOW / 1000 } });
  const p = await tab(data);
  p.view.topics.show("shipped", p.cx, "bandroom");
  const see = p.find("topic-see");
  see.link("file:///tmp/x.sh", p.cx);
  see.link("https://elsewhere.example/", p.cx);
  see.link("https://box.example/shed.html", p.cx);
  await p.settle();
  assert.deepEqual(globalThis.fake.ran.filter(([cmd]) => cmd === "open").map(([, a]) => a), [["https://box.example/shed.html"]]);
});

test("the question of an open card is said once, and a finished step is listed once", async () => {
  const glance = paged({ paint: page({ came: [{ id: "r1", kind: "step", text: "Sand the wall", at: at(10) }] }) });
  const t = glance.projects.flatMap((p) => p.topics).find((x) => x.name === "paint");
  Object.assign(t, { turn: "you", act: "answer it", state: "needs", line: "Which white for the wall?", steps: [{ n: 1, name: "Sand the wall", done: true }], cards: [{ id: "c1", text: "Which white for the wall?" }] });
  const p = await tab(glance);
  p.view.topics.open = "paint";
  assert.equal(p.text().match(/Which white for the wall\?/g).length, 1);
  p.click("fold-about");
  assert.equal(p.text().match(/Sand the wall/g).length, 1);
});

test("a moment is said in words where Herdr's own words for a date look at no options", (t) => {
  for (const name of ["toLocaleDateString", "toLocaleTimeString", "toLocaleString"]) t.mock.method(Date.prototype, name, () => "12/30/2026, 02:05:00 PM");
  assert.equal(lib.stampOf(new Date(2026, 11, 30, 14, 5).toISOString()), "Dec 30, 2:05 PM");
  assert.equal(lib.stampOf(new Date(2026, 0, 2, 0, 30).toISOString()), "Jan 2, 12:30 AM");
  assert.equal(lib.stampOf(undefined), "");
  assert.equal(lib.dayWords(new Date(2026, 11, 30, 14, 5).getTime()), "Wed, Dec 30");
});
