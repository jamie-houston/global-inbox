// The Projects word of Overview: what the two sides say, and its buttons, pressed without Herdr.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import * as lib from "../screens/task-list/lib.js";
import { filled } from "./fill.mjs";
import { open } from "./mail_harness.mjs";
import { both, cards, glanceShape, makeBoard, status, topics } from "./needs_fixture.mjs";

/** The tab on made-up lists. `answers[command]`: that command's result instead. */
async function tab(word, answers = {}) {
  const now = { questions: both.questions, queue: both.queue, status, mixes: [], cards, board: makeBoard(12), messages: { me: "jordy", messages: [] }, mail: { snoozed: {} }, show: [], "projects-at-a-glance": topics };
  globalThis.fetch = async () => { throw new Error("no server"); };
  const p = await open(async (cmd, args) => (answers[args[0]] ? { code: 1, stdout: "", stderr: answers[args[0]] } : { code: 0, stdout: args[0] === "messages" && cmd.endsWith("/gi") ? "[]" : args[0] in now ? JSON.stringify(now[args[0]]) : "", stderr: "" }), word);
  await p.settle();
  return { ...p, now, asked: (name) => globalThis.fake.ran.map(([, a]) => a).filter((a) => a[0] === name) };
}

const shownData = { ...both, questions: [], cards };
const names = (side) => side.states.map((g) => [g.name, g.rows.map((r) => r.key)]);

test("the left side: every project by where it stands, what has no project by area, and each card counted on one line", () => {
  const side = lib.leftSide(shownData, topics);
  assert.deepEqual(names(side), [["Needs you", ["bandroom", "garden", "global-inbox"]], ["Only tasks", ["credit-cards"]]]);
  assert.deepEqual(side.areas.map((r) => [r.key, r.name, r.state]), [["area:home", "Home", "needs"], ["", "No project", "idea"]]);
  assert.equal(Object.values(side.rows).reduce((n, r) => n + r.n, 0), lib.needs(shownData).length);
  assert.deepEqual([side.rows.bandroom.side, side.rows.garden.line, side.rows["credit-cards"].name], ["1 of 8 done", "at a dialog", "Credit cards"]);
  assert.deepEqual(lib.leftSide({}, null), { states: [], areas: [], rows: {} });
});

test("gi's own questions count on their project's line too, so the sum is still the number", () => {
  const data = { ...both, cards };
  const side = lib.leftSide(data, topics);
  assert.equal(Object.values(side.rows).reduce((n, r) => n + r.n, 0), lib.needs(data).length);
  assert.ok(side.rows.garden.n >= 1);
});

test("a project whose cards are gone or filtered stands where the rest of it does", () => {
  const none = { ...shownData, questions: [], cards: { ...cards, items: [] } };
  assert.deepEqual(names(lib.leftSide(none, topics)), [["Needs you", ["bandroom", "garden"]], ["Only tasks", ["credit-cards"]], ["Done", ["global-inbox"]]]);
  const filtered = lib.leftSide(shownData, topics, { whose: { kind: "project", value: "project:bandroom" } });
  assert.deepEqual(Object.keys(filtered.rows), ["bandroom"]);
});

test("an active project with nothing open has its line after Only tasks, and its page says so", async () => {
  const bare = { project: "attic", area: null, name: "attic", rest: "nothing", first: "", side: "1 put off", ids: [] };
  const glance = { ...topics, lines: [...topics.lines, bare] };
  const side = lib.leftSide(shownData, glance);
  assert.deepEqual(names(side).slice(1), [["Only tasks", ["credit-cards"]], ["Nothing open", ["attic"]]]);
  assert.deepEqual([side.rows.attic.line, side.rows.attic.side, side.rows.attic.dot], ["", "1 put off", "ring"]);
  const p = await tab("topics");
  p.now["projects-at-a-glance"] = glance;
  p.view.refresh(p.cx);
  await p.settle();
  assert.doesNotMatch(p.text(), /^Nothing open$/m); // the left side's head has its number
  p.click("project-attic");
  assert.match(p.text(), /^Nothing open$/m);
});

test("more than six of a state: five and \"N more\", with the picked one kept", () => {
  const many = { ...topics, lines: Array.from({ length: 9 }, (_, i) => ({ project: `p${i}`, area: null, name: `p${i}`, rest: "tasks", first: "", side: "1 task", ids: [] })) };
  const data = { cards: { ...cards, items: [] } };
  const cut = lib.leftSide(data, many, { pick: "p8" }).states[0];
  assert.deepEqual([cut.n, cut.rows.map((r) => r.key), cut.more], [9, ["p0", "p1", "p2", "p3", "p4", "p8"], "3 more"]);
  assert.equal(lib.leftSide(data, many, { open: new Map([["st:tasks", true]]) }).states[0].rows.length, 9);
});

test("the number on Projects is the cards in Needs me and the sum over the left side, with 0, 1 and 40", async () => {
  for (const n of [0, 1, 40]) {
    const items = Array.from({ length: n }, (_, i) => ({ id: `q:bandroom:${i}`, kind: "question", project: "project:bandroom", needs: true, title: "x", text: `Question ${i}?`, key: `bandroom:${i}`, ask: "yesno", choices: [], actions: ["answer"], thread: [] }));
    const data = { questions: [], cards: { ...cards, items, snoozed: [] } };
    const glance = { ...topics, lines: [{ project: "bandroom", area: null, name: "bandroom", rest: "tasks", first: "", side: "", ids: items.map((i) => i.id) }] };
    assert.equal(lib.counts(data).needs, n);
    assert.equal(Object.values(lib.leftSide(data, glance).rows).reduce((s, r) => s + r.n, 0), n);
    const list = lib.oneList(data, { open: new Map([["needs:all", 100]]) });
    assert.equal(list.ids.length, n);
  }
});

test("the picked project: by where its topics stand; none of its own, none shown", () => {
  const v = lib.projectView(topics, "bandroom");
  assert.equal(v.name, "bandroom");
  assert.deepEqual(v.groups.map((g) => [g.name, g.rows.map((r) => r.name)]), [["Needs you", ["paint"]], ["With the desk", ["broken-one"]], ["Working now", ["worker-repairs"]],
    ["Planned", ["next-one", "wordy"]], ["Waiting", ["held"]], ["No plan yet", ["bare"]]]);
  assert.deepEqual(v.groups.map((g) => [g.open, g.tail]), [[true, ""], [true, ""], [true, ""], [false, "next: next one"], [false, "first back Dec 30"], [false, ""]]);
  assert.deepEqual([v.done.rows.map((r) => r.name), v.groups[3].rows.map((r) => r.nr), v.groups[3].rows[0].side], [["shipped"], [1, 2], "1 of 2 steps"]);
  assert.equal(lib.projectView(topics, "").name, "No project");
  assert.equal(lib.projectView(topics, "garden", (p) => p === "bandroom"), null); // Filter hides it
  assert.equal(lib.projectView(topics, "credit-cards"), null);
});

test("one topic: its steps ticked or not, and of each session a button or the words why there is none", () => {
  const v = lib.topicView(topics, "worker-repairs");
  assert.deepEqual(v.steps.map((s) => [s.mark, s.side]), [["✓", ""], ["✓", ""], ["●", "now"]]);
  assert.deepEqual(v.sessions.live.map((e) => [e.words, e.button, e.note]), [["working on “fix it” (impl)", "Go to session", ""], ["idle (impl)", null, "open in the Claude app"]]);
  assert.deepEqual(v.sessions.earlier.map((e) => [e.button, e.note]), [["Reopen session", ""], [null, "no longer saved"], [null, "its folder is gone"]]);
  assert.deepEqual(lib.topicView(topics, "broken-one").steps, []);
  assert.deepEqual(lib.topicView(filled(topics)[0], "shipped").show.map((b) => b.label), ["OK", "Send feedback"]);
  assert.equal(lib.topicView(topics, "no-such"), null);
});

test("the tab opens on All projects; a project's topic opens with its card's own buttons, and the way back leads to its project", async () => {
  const p = await tab("topics");
  assert.equal(p.view.topics.proj, null);
  assert.ok(p.find("card"), "the first card of what needs you is open");
  p.click("project-bandroom");
  assert.match(p.text(), /^▸ Planned · 2, next: next one$/m);
  assert.doesNotMatch(p.text(), /Shipped\./);
  p.view.topics.show("paint", p.cx, "bandroom");
  assert.ok(p.find("card"));
  p.click("card-q:bandroom:quote");
  p.click("a-c-Yes");
  await p.settle();
  assert.deepEqual(p.asked("answer"), [["answer", "bandroom:quote", "yes"]]);
  assert.equal(p.view.topics.open, "paint"); // still there, read again after the answer
  assert.ok(p.asked("projects-at-a-glance").length > 1);
  assert.equal(globalThis.fake.shared["needs-me.view"].topic, "paint"); // and after leaving the tab
  p.click("topics-back");
  assert.equal(p.view.topics.open, null);
  p.click("project-garden");
  assert.equal(globalThis.fake.shared["needs-me.view"].proj, "garden");
  p.click("fold-state:done:garden");
  assert.ok(p.find("topic-fence"));
});

test("a picked project stays when the order changes, and after the tab is closed", async () => {
  const p = await tab("topics");
  p.click("project-garden");
  p.now["projects-at-a-glance"] = { ...topics, projects: [...topics.projects].reverse() };
  p.view.refresh(p.cx);
  await p.settle();
  assert.ok(p.find("topic-at-a-dialog"));
  assert.equal(globalThis.fake.shared["needs-me.view"].proj, "garden");
});

test("a kept view on Needs you opens All projects", async () => {
  const p = await tab("needs");
  assert.deepEqual([p.view.word, p.view.topics.proj, p.view.topics.needsMe], ["topics", null, true]);
});

test("Go to session and Reopen run what the list says, once; a session without them shows why", async () => {
  const p = await tab("topics");
  p.click("project-bandroom");
  p.click("topic-worker-repairs");
  p.click("fold-sessions");
  assert.match(p.text(), /open in the Claude app/);
  p.click("session-s-work");
  p.view.topics.run(["resume", "s-work"], p.cx); // A second press that got through all the same
  await p.settle();
  assert.deepEqual([p.asked("continue"), p.asked("resume")], [[["continue", "t9"]], []]);
  p.click("earlier-topic:worker-repairs");
  assert.equal(p.find("session-s-gone"), undefined);
  p.click("session-s-old");
  await p.settle();
  assert.deepEqual(p.asked("resume"), [["resume", "s-old"]]);
});

test("a press on a session's name opens its page, with why it is still there; its button runs once and nothing else", async () => {
  const p = await tab("topics");
  p.click("project-bandroom");
  p.click("topic-worker-repairs");
  p.click("fold-sessions");
  const t = p.view.topics.data.projects.flatMap((x) => x.topics).find((x) => x.name === "worker-repairs");
  Object.assign(t.sessions.find((e) => e.id === "s-work"), { kept: "Finished, the desk closes it", turn: "desk" });
  p.text(); // drawn with the fold open
  p.view.shiftedAt = 0; // the fold just moved the list
  p.click("page-s-work");
  await p.settle();
  assert.equal(p.view.topics.open, "session:s-work");
  assert.match(p.text(), /With the desk: finished, the desk closes it\nYou: nothing\./);
  assert.match(p.text(), /Its topic/);
  assert.deepEqual([p.asked("continue"), p.asked("resume")], [[], []]); // opening the page opens no session
  p.click("session-s-work");
  p.view.topics.run(["resume", "s-work"], p.cx);
  await p.settle();
  assert.deepEqual([p.asked("continue"), p.asked("resume")], [[["continue", "t9"]], []]);
  p.click("session-topic");
  assert.equal(p.view.topics.open, "worker-repairs");
});

test("an answer on no topic that nobody took is on top of what needs you, and opens", async () => {
  const p = await tab("topics");
  p.click("loose-demo:loose");
  assert.match(p.text(), /You answered “yes”, and no session has taken it/);
});

test("Done runs once and its refusal shows; one reading gives the cards and the projects", async () => {
  const p = await tab("topics", { topic: "task-session: a card of it is still open: “x”. Answer it first" });
  assert.deepEqual([p.asked("projects-at-a-glance").length, p.asked("cards").length], [1, 0]);
  p.click("project-bandroom");
  p.click("fold-state:planned:bandroom");
  p.click("topic-next-one");
  p.click("topic-more");
  p.click("topic-done");
  p.view.topics.run(["topic"], p.cx);
  assert.match(p.text(), /Working…/);
  await p.settle();
  assert.deepEqual(p.asked("topic"), [["topic", "--", "done", "next-one"]]);
  assert.match(p.text(), /A card of it is still open/);
});

test("Search finds a topic by its name and its words, and opens it beside the results", async () => {
  const p = await tab("needs");
  p.view.searchBox.set_value("sand it");
  p.view.seek(p.cx);
  await p.settle();
  p.view.look(p.cx);
  assert.deepEqual(p.view.hits.chips.find(([n]) => n === "Topics"), ["Topics", 2]);
  p.view.open("p:next-one", p.cx);
  p.click("fold-about");
  assert.match(p.text(), /What next-one is/);
  assert.equal(p.find("topics-back"), undefined);
});

test("the number on Projects is the same whichever project is picked", async () => {
  const p = await tab("topics");
  const before = p.text().match(/Projects \d+/)[0];
  p.click("project-garden");
  assert.equal(p.text().match(/Projects \d+/)[0], before);
  assert.equal(lib.WORDS.map(([, w]) => w).join(" "), "Projects Messages Mail Jobs");
});

test("Hermes away: the list is there and says how old Todoist's lines are; an unread list says why, an old one stays", async () => {
  const at = Date.parse("2026-12-21T12:00:00");
  assert.match(lib.todoistAge({ tasks_as_of: "2026-12-21T11:40" }, at), /20 min old/);
  assert.match(lib.todoistAge({ tasks_as_of: "never" }), /never read/);
  assert.equal(lib.todoistAge(topics), null);
  const broken = {}, p = await tab("topics", broken);
  p.click("project-bandroom");
  broken["projects-at-a-glance"] = "it broke";
  p.view.refresh(p.cx);
  await p.settle();
  assert.match(p.text(), /Can't refresh the projects: it broke/);
  assert.ok(p.find("topic-broken-one"));
  assert.match((await tab("topics", { "projects-at-a-glance": "it broke" })).text(), /Can't read the projects: it broke/);
});

test("the saved shape draws", async () => {
  const p = await tab("topics");
  p.now["projects-at-a-glance"] = glanceShape;
  p.view.refresh(p.cx);
  await p.settle();
  p.click("project-demo-label");
  assert.match(p.text(), /Which door\?/);
  p.view.topics.show("phone-page", p.cx, "demo-label");
  assert.match(p.text(), /Next: The page\.|The page/);
  assert.doesNotMatch(p.text(), /Step 1: The page/);
});

test("a Todoist label is called a label on screen, and stays `topic` in what is saved and run", () => {
  const data = { ...both, board: makeBoard(12) };
  const by = { filters: [["topic", "review"]], by: "topic", sort: "rank" };
  assert.equal(lib.filterWords(data.board, by), "label is Review");
  assert.ok(lib.taskGroups(data, { filters: [], by: "topic", sort: "rank" }).some((g) => g.name === "no label"));
  assert.ok(lib.boardCard(data, "b:t1002").attrs.some((a) => a.name === "topic"));
});

test("a finished topic whose task is still open has its own Done, which closes the task", async () => {
  const p = await tab("topics");
  p.click("project-bandroom");
  p.click("fold-state:done:bandroom");
  p.click("topic-shipped");
  assert.match(p.text(), /Its task is still open/);
  p.click("close-task-shipped");
  await p.settle();
  assert.deepEqual(p.asked("done"), [["done", "t7"]]);
  assert.equal(lib.topicView(topics, "paint").close, null);
});

test("tasks worked on with no project note stand under No project, each with its button or why there is none", async () => {
  const v = lib.projectView(topics, "");
  assert.deepEqual(v.loners.map((x) => [x.name.slice(0, 14), x.button, x.note]), [["Mend the chair", "Go to session", ""], ["A very long li", null, "no longer saved"]]);
  assert.deepEqual(lib.projectView(topics, "garden").loners, []);
  const p = await tab("topics");
  p.click("project-");
  p.click("loner-t8");
  await p.settle();
  assert.deepEqual(p.asked("continue"), [["continue", "t8"]]);
});

test("a project's page has its open tasks as one line, the backlog last; a press opens the task's card there", async () => {
  const board = makeBoard(40);
  const { now, back } = lib.tasksOn({ ...shownData, board }, "bandroom");
  assert.ok(now.length && back.length);
  const all = lib.boardTasks(board).filter((t) => t.project === "bandroom" && t.state !== "done").map((t) => `b:${t.id}`);
  assert.deepEqual([...now, ...back].map((x) => x.row.id).sort(), all.sort());
  const p = await tab("topics", {});
  p.now.board = board;
  p.view.refreshBoard(p.cx);
  await p.settle();
  p.click("project-bandroom");
  assert.equal(p.find(`row-${now[0].row.id}`), undefined);
  assert.match(p.text(), new RegExp(`^▸ Tasks · ${now.length + back.length}, ${now.length} to do · ${back.length} in the backlog$`, "m"));
  p.click("fold-tasks:bandroom");
  assert.ok(p.find(`row-${now[0].row.id}`));
  assert.ok(p.find(`row-${back[0].row.id}`));
  p.click(`row-${now[0].row.id}`);
  assert.ok(p.find("card"));
  const once = () => [p.ids().filter((i) => i === "card").length, p.ids().filter((i) => i === "a-done").length];
  assert.deepEqual(once(), [1, 1], "in its line's place, with its own buttons, and nowhere else");
  assert.ok(p.find("topic-broken-one"), "still on the project's page");
  p.click(`row-${back[0].row.id}`);
  assert.deepEqual(once(), [1, 1], "a backlog task too");
  const before = p.ids().indexOf("card");
  p.view.closed.add(back[0].row.ref); // Done was sent; the list isn't read again yet
  assert.deepEqual([once()[0], p.ids().indexOf("card")], [1, before], "the closed one that is open keeps its place");
});

test("a put-off card in a topic says so, and isn't a line to press", async () => {
  const data = structuredClone(topics), paint = data.projects[0].topics.find((t) => t.name === "paint");
  paint.cards.push({ id: "q:later", kind: "question", text: "Which brush?", needs: false, waits_for_reply: false });
  const p = await tab("topics");
  p.now["projects-at-a-glance"] = data;
  p.view.refresh(p.cx);
  await p.settle();
  p.click("project-bandroom");
  p.view.topics.show("paint", p.cx, "bandroom");
  assert.match(p.text(), /Put off: Which brush\?/);
  assert.equal(p.find("card-q:later")?.click ?? null, null);
});

test("a put-off card says until when, and can be brought back", async () => {
  const data = structuredClone(topics), paint = data.projects[0].topics.find((t) => t.name === "paint");
  paint.cards.push({ id: "q:later", kind: "question", text: "Which brush?", needs: false, waits_for_reply: false, until: new Date(2026, 11, 31).getTime() });
  const p = await tab("topics");
  p.now["projects-at-a-glance"] = data;
  p.view.refresh(p.cx);
  await p.settle();
  p.click("project-bandroom");
  p.view.topics.show("paint", p.cx, "bandroom");
  assert.match(p.text(), /Put off until Thu, Dec 31: Which brush\?/);
  p.click("back-q:later");
  await p.settle();
  assert.deepEqual(p.asked("unsnooze"), [["unsnooze", "q:later"]]);
});

test("Filter shuts the opened topic of a project it hides, and unfiltered it is back", async () => {
  const p = await tab("topics");
  p.click("project-bandroom");
  p.view.topics.show("paint", p.cx, "bandroom");
  p.view.shows = (project) => project === "garden";
  assert.equal(p.find("topics-back"), undefined);
  p.view.shows = () => true;
  assert.ok(p.find("topics-back"));
});

test("a button pressed on the project's own page says it is working", async () => {
  const p = await tab("topics");
  p.click("project-");
  p.click("loner-t8");
  assert.match(p.text(), /Working…/);
  await p.settle();
  assert.doesNotMatch(p.text(), /Working…/);
});

test("narrow: a session's name keeps some width, and long words give way", async () => {
  const p = await tab("topics");
  p.click("project-bandroom");
  p.click("topic-worker-repairs");
  p.click("fold-sessions");
  const [, name, words] = p.find("session-s-work") ? rowOf(p, "session-s-work") : [];
  assert.ok(name.min_w_ >= 80, "the name has a least width");
  assert.ok(!("flex_none_" in words));
  p.click("topics-back");
  p.click("fold-state:done:bandroom");
  p.click("topic-shipped");
});

/** Every node drawn, and the row that holds the button `id`. */
function nodes(p) {
  const out = [], walk = (n) => { if (typeof n === "object" && n) { out.push(n); n.kids?.forEach(walk); } };
  walk(p.view.render(p.cx));
  return out;
}
const rowOf = (p, id) => nodes(p).find((n) => n.kids?.some((k) => k?.id_ === id)).kids;

test("the project's page lists each topic's open sessions under it, with a way to them that doesn't open the topic", async () => {
  const rows = lib.projectView(topics, "bandroom").groups.flatMap((g) => g.rows);
  assert.deepEqual(rows.find((r) => r.name === "worker-repairs").live.map((e) => [e.name, e.state, e.button, e.note]),
    [["worker", "working", "Go to session", ""], ["app one", "idle", null, "open in the Claude app"]]); // ended and paused ones stay in the topic
  assert.deepEqual(rows.find((r) => r.name === "next-one").live, []);
  const p = await tab("topics");
  p.click("project-bandroom");
  assert.match(p.text(), /app one[\s\S]*idle[\s\S]*open in the Claude app/);
  assert.doesNotMatch(p.text(), /gone one|moved one/);
  p.click("live-s-work");
  await p.settle();
  assert.deepEqual(p.asked("continue"), [["continue", "t9"]]);
  assert.equal(p.view.topics.open, null);
  p.click("topic-worker-repairs"); // and the topic itself is as it was
  p.click("fold-sessions");
  assert.ok(p.find("session-s-work"));
});
