#!/usr/bin/env node
// Draws every state of the "Needs me" screen off screen: a throwaway folder per state (outside Herdr's mods folder) holds a copy of
// task-list with a made-up state in preview.js, and `herdr-app check` draws its first frame. Nothing opens on a screen.
// Not a test_ file: it needs the real `herdr-app`, so run it by hand: node tests/screens_check.mjs [STATE...]
import { execFile, execFileSync } from "node:child_process";
import { copyFileSync, cpSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";

const here = new URL("..", import.meta.url).pathname;
import { ITEMS, answer, item } from "./mail_fixture.mjs";
import { heard, sendOne, sendTwo } from "./guest_fixture.mjs";
import { big } from "./plans_fixture.mjs";
import { both, cards, lostCards, makeBoard, manySaid, queue, questions, said, shape, status, topics, glanceShape } from "./needs_fixture.mjs";
import { lookupShown, NEWS, newsShown } from "./pictures_world.mjs";
import * as lib from "../screens/task-list/lib.js";
const real = both;
const board = makeBoard(150);
const withBoard = { ...real, board };
const lone = { ...real, board: makeBoard(12) };
const asks = (id) => `q:${id}`;
// a topic with issues and a pull request on it: the presses, one on its way, and what came of one, with its Undo
const hung = [1, 2, 3].map((n) => ({ ref: `github:example/garden#${n}` }));
const oneIssue = (n, more = {}) => ({ ref: `github:example/garden#${n}`, kind: "issue", title: "The gate sticks when it rains ".repeat(n), url: `https://example.invalid/garden/issues/${n}`, state: "open", says: "Open", can: { done: null }, version: "v1", seen: Date.now() / 1000, ...more });
const itemTopics = { ...topics, projects: topics.projects.map((p) => ({ ...p, topics: p.topics.map((t) => (t.name === "paint" ? { ...t, items: hung } : t)) })) };
const withItems = (pressed = {}) => ({ data: itemTopics, open: "paint", items: { paint: { ids: JSON.stringify(hung.map((h) => h.ref)), at: Date.now(), got: { problems: [], items: [oneIssue(1), oneIssue(2, { state: "done", says: "Closed", can: { reopen: null } }), oneIssue(3, { kind: "pr", can: {} })] } } }, pressed });
const tab = (id, index, name, active = false) => ({ id, index, name, named: true, active });
const herdr = (...tabs) => ({ own: "t3", spaces: [{ id: "s1", name: "mynotes", active: true, tabs }] });
const there = herdr(tab("t1", 1, "front desk"), tab("t2", 2, "impl"), tab("t3", 3, "Needs me", true));
const home = { kind: "area", value: "home" }, bandroom = { kind: "project", value: "project:bandroom" };
const long = "A very long subject that goes on ".repeat(12);
const now = Date.now(), away = "error sending request: connection refused";
const mail = (more = {}, items = ITEMS) => ({ word: "mail", data: real, status, mail: { data: answer(items), at: now, fresh: true, ...more } });
const picked = (pick, more = {}, items = ITEMS) => mail({ pick, ...more }, items);
const school = ITEMS.find((i) => i.id === "school"), asking = (more) => ({ action: "trash", item: school, h: {}, mode: "", titles: null, error: null, ...more });
const picker = (more) => ({ ids: ["school"], labels: null, on: [], error: null, busy: false, ...more });
const mails = {
  list: mail({ archivedToday: 9 }), "archived-one": mail({ archivedToday: 1 }), picked: picked("bank", { words: "half an answer" }),
  "many-emails": picked("shop1", { open: ["promo-archive"] }), "batch-open": mail({ open: ["promo-archive", "other-trash"] }),
  dated: picked("dated:form"), summary: picked("x", {}, [item("x", "followup", "now", "task", "bill", { summary: "Made up.", why: "It is due." })]),
  "card-gone": picked("nope"), talked: picked("school", { talked: ["school"] }), talking: picked("school", { talking: true }),
  "snooze-choices": picked("school", { snoozing: true }), hiding: picked("school", { hiding: true }),
  hidden: mail({ snoozed: { bank: now + 9e6, feed: now + 9e6 } }), "all-hidden": mail({ snoozed: { x: now + 9e6 } }, [item("x", "followup", "now", "task", "bill")]),
  "hidden-unread": mail({ hiddenError: "task-session mail exited 1" }),
  "labels-loading": picked("school", { picker: picker({ busy: true }) }), "labels-list": picked("school", { picker: picker({ labels: ["home", "taxes/2026", long], on: ["home"] }) }),
  "labels-many": picked("shop1", { picker: picker({ ids: ["shop1", "shop2"], labels: Array.from({ length: 120 }, (_, n) => `label ${n}`) }) }),
  "labels-error": picked("school", { picker: picker({ error: away }) }),
  rule: mail({ asking: asking() }), "rule-looking": mail({ asking: asking({ mode: "sender" }) }), "rule-sender": mail({ asking: asking({ mode: "sender", titles: ["One", "Two"] }) }),
  "rule-subject": mail({ asking: asking({ mode: "subject", titles: [school.title, "Two"] }) }), "rule-error": mail({ asking: asking({ mode: "sender", error: away }) }),
  "undo-task-left": mail({ note: { text: "The task was not deleted.", tasks: ["t1", "t2"] }, past: [{ items: [school], action: "keep" }] }),
  checking: mail({ checking: true }), failed: picked("school", { errors: { school: "HTTP Error 502" }, note: { text: "1 did not go through: HTTP Error 502", tasks: [] } }),
  empty: mail({ archivedToday: 0 }, []), "empty-archived-unknown": mail({ archivedToday: null }, []),
  // 150 emails, each text as long as Hermes sends it
  long: picked("l3", { open: ["promo-archive"], errors: { l3: long }, note: { text: long, tasks: [] } }, Array.from({ length: 150 }, (_, n) => item(`l${n}`, "archived",
    ["now", "know", "routine"][n % 3], "archive", "promo", { title: `${long.slice(0, 115)}${n}`, sender: long.slice(0, 60), summary: long.slice(0, 240), why: long.slice(0, 240), labels: [long, "b"] }))),
  "away-old-list": picked("school", { fresh: false, error: away, at: now - 42 * 60000, words: "kept words" }), "away-never-read": { word: "mail", data: real, status, mail: { error: away } },
  loading: { word: "mail", data: real, status }, "without-gi": { ...picked("school"), data: null, error: "gi: can't read the record" },
  "line-under-needs-you": { ...mail(), word: "needs" }, "line-under-needs-you-old": { ...mail({ fresh: false, error: away }), word: "needs" },
  "line-under-needs-you-unread": { word: "needs", data: real, status, mail: { error: away } },
};
// A family request, and a session stopped at a question
const family = { ...real, cards: { ...cards, items: cards.items.map((i) => (i.id === "t:t9101" ? { ...i, request: "Pip" } : i)) } };
const familyBoard = { ...real, board: { ...board, columns: Object.fromEntries(Object.entries(board.columns).map(([k, l]) => [k, l.map((t) => (t.id === "t1002" ? { ...t, request: "Pip" } : t))])) } };
const stopped = { ...there, terminals: [{ address: "a1", state: "live", status: "blocked", name: long, labels: { project: "garden" } }] };
const plain = { what: "", project: "", area: "", status: "", step: "", due: "", place: "", minutes: 0, show: "", group: "project", order: "", agent: null, filters: [] };
// A table of tasks by its filters, group and order, picked and not kept; `list`: the views there are
const table = ({ filters = [], by = "state", sort = "rank" } = {}, list = [], shaping = {}) => ({ list, shaping, draft: { ...plain, what: "task", filters, group: by === "state" ? "status" : by, order: sort === "rank" ? "" : sort } });
const task = (name, more = {}) => ({ ...plain, name, what: "task", group: "status", ...more });
const agents = task("Agent queue", { filters: [["agent", "*"]] }), fifteen = task("15 minutes at home", { area: "home", minutes: 15, agent: "pretend" });
const mine = [agents, task("Bandroom", { project: "bandroom" }), fifteen];
const many = [...mine, { ...plain, name: "Asks", what: "asks" }, task(long), ...Array.from({ length: 25 }, (_, n) => task(`Saved ${n}`, { minutes: n + 1 }))];
const idle = { ...status, queue: null, task: null };
const mixed = (more = {}, on = agents.name, list = mine) => ({ word: "topics", inside: true, data: withBoard, status: idle, views: { list, on }, ...more });
const reading = (kind, title, text, labels, box, more = []) => ({ turn: null, msg: "", got: { kind, is: "f1", title, text, buttons: { more: [], show: [
  ...labels.map((label, n) => ({ id: "answer", label, value: `${n + 1}`, ...(kind === "choice" && !n && { main: true }) })), ...(box ? [{ box }, { id: "feedback", label: "Send feedback" }] : []), { id: "go", label: "Go to session" }] } } });
const asksLeave = { a1: reading("permission", "Do you want to proceed?", `Bash command\n\n${"cd garden && make beds --all --with 'peas and beans' \\\n  | tee beds.txt\n".repeat(6)}\nPlants all the beds`, ["Yes, this once", "No"], "No, and say what to do instead") };
const asksWhich = { a1: reading("choice", "Which photo goes on top of the page about the garden?", "The table: with the lamp on\nThe hands: close by", ["The table (recommended)", "The hands", "No photo"], "Or type an answer") };
const rests = (status) => ({ ...there, terminals: [{ address: "a1", state: "live", status, turn: 4, name: long, labels: { project: "garden" } }] });
const inChat = (kind, title, text, first = []) => ({ a1: { turn: 4, msg: kind === "error" ? "error" : "rests", got: { kind, is: "chat-1", asked: ["chat-1"], title, text, buttons: { more: [], show: [...first,
  { box: "Type an answer" }, { id: "feedback", label: "Send feedback" }, { id: "enough", label: "No answer needed" }, { id: "go", label: "Go to session" }] } } } });
const asksChat = inChat("chat", "Shall I plant the beans along the fence as well, or leave that bed empty until the spring?", `The peas are in. ${"The bed along the fence is still free. ".repeat(12)}`);
const asksOn = inChat("error", "It stopped on an error", "API Error: Connection dropped", [{ id: "answer", label: "Continue", value: "1" }]);
const asksMany = { a1: reading("unread", "3 questions in one window", "Beds · Dates · Seeds. Answer these in its own window: from here a press could land on the wrong one.", []) };
const last = (more) => ({ ...idle, last: [{ mix: "Agent queue", at: new Date(now - 9e6).toISOString(), ends: { done: 1, asked: 1, cant: 1 }, stopped: false, ...more }] });
const lines = ["15:02  t1 started: Fix it", "15:10  t1 done"];
const mixStates = {
  few: { word: "needs", data: real, status: idle, views: { list: mine }, picking: true }, many: mixed({}, agents.name, many), "many-picked-long": mixed({}, long, many), "picked-area": mixed({}, fifteen.name),
  idle: mixed(), ended: mixed({ status: last() }), stopped: mixed({ status: last({ stopped: true, ends: {} }) }), agents: mixed({ choosingAgent: true, status: { ...idle, agents: [...status.agents, { name: "antigravity", model: null, room: null, open_only: true }] } }),
  running: mixed({ status: { ...status, queue: "Agent queue", mix: "Agent queue", lines } }), "running-other": mixed({ status: { ...status, queue: long, lines }, said: true }),
  between: mixed({ status: { ...status, queue: "Agent queue", task: null } }), said: mixed({ status: { ...last(), lines }, said: true }),
  "said-long": mixed({ status: { ...last(), lines: Array.from({ length: 40 }, () => long) }, said: true }), "said-nothing": mixed({ said: true }),
  refused: mixed({ notice: "gi: a worker is already running (process 12). One at a time." }), unread: mixed({ views: { list: null, error: "gi: views.json doesn't read" } }),
  "status-unread": mixed({ status: null }), away: mixed({ data: { ...withBoard, failed: { board: away }, boardAge: 7 * 60000 } }), "away-never-read": mixed({ data: { ...real, failed: { board: away } } }),
  "in-mail": { ...mail(), views: { list: mine } }, empty: mixed({ data: { questions: [], queue: [], cards: null, board: makeBoard(0), failed: {} } }),
};
const waits = { ...cards, items: cards.items.map((i) => (["q:bandroom:colour", "t:t9101"].includes(i.id) ? { ...i, needs: false, group: "running", waits_for_reply: true } : i)) };
const talk = (more = {}, data = {}) => ({ word: "messages", data: { ...withBoard, cards: lostCards, said, ...data }, status, ...more });
const noneSaid = { mine: { me: "jordy", messages: [] }, agents: [], failed: {} };
const messages = {
  list: talk(), agents: talk({ talk: { agents: true } }), who: talk({ menu2: { kind: "who" }, talk: { who: "codex" } }), project: talk({ whose: bandroom }), empty: talk({}, { said: noneSaid }), "empty-whose": talk({ whose: home }, { said: noneSaid }),
  loading: talk({}, { said: null }), long: talk({}, { said: manySaid(400, long) }), "long-last-page": talk({ talk: { page: 7 } }, { said: manySaid(400, long) }), "long-picked": talk({ pick: "m:s:n0", past: true }, { said: manySaid(400, long) }),
  "away-one": talk({}, { said: { ...said, agents: null, failed: { agents: away } } }), "away-both": talk({}, { said: { mine: null, agents: null, failed: { mine: away, agents: away } } }), "no-cards": talk({ pick: "m:s:lost" }, { cards: null }),
  ...Object.fromEntries([...said.mine.messages.map((m) => `m:s:${m.id}`), ...said.agents.map((m) => `m:g:${m.id}`)].map((pick) => [`card-${pick.slice(4)}`, talk({ pick, past: true, talk: { agents: ["m:s:wire", "m:g:g4"].includes(pick) } })])),
  "card-folded": talk({ pick: "m:s:lost" }), "card-busy": talk({ pick: "m:s:lost", busy: { "t1002:pdf": "again" } }), "card-gone": talk({ pick: "m:s:nope" }),
  "came-back-up": talk({ word: "needs", pick: "c:a:lost" }), "came-back-up-snooze": talk({ word: "needs", pick: "c:a:lost", snoozing: true, past: true }), "on-a-task": talk({ word: "tasks", pick: "b:t1002", past: true }),
};
const topicked = (more = {}, view = {}) => ({ word: "topics", data: real, status, topics: { data: topics, ...more }, ...view });
const names = topics.projects.flatMap((p) => p.topics.map((t) => t.name));
const manyProjects = Array.from({ length: 12 }, (_, n) => ({ ...topics.projects[0], project: `p${n}`,
  topics: Array.from({ length: n ? 5 : 60 }, (_, i) => ({ ...topics.projects[0].topics[i % 8], name: `n${n}-${i}`, line: long })) }));
// one topic with several sessions open at once, long names among them, on the project's own page
const busy = [["s-a", "worker", "works"], ["s-b", long, "waits"], ["s-c", "a private session", "idle"], ["s-d", "app one", "idle"]]
  .map(([id, name, state], n) => ({ id, name, role: "impl", state, step: null, ...(n < 3 ? { button: "Go to session", args: ["resume", id] } : { note: "open in the Claude app" }) }));
// talks of a project's page: one long one, one slow, one that takes work
const line = (talk, n, more = {}) => ({ id: `${talk}${n}`, talk, text: `Which colour for the hall? ${n}`, at: new Date(now - (40 - n) * 6e4).toISOString(), state: "done", why: "", reply: `The warm white.\n${long.repeat(n ? 30 : 1)}`, reply_at: new Date(now - (40 - n) * 6e4 + 3e4).toISOString(), needs: "", ...more });
const talked = { ...topics, projects: topics.projects.map((p) => (p.project !== "bandroom" ? p : { ...p, older_quick: 2, since: new Date(now - 9e7).toISOString(), quick: [...Array.from({ length: 30 }, (_, n) => line("long", n, n === 29 ? { state: "slow", reply: "", reply_at: null } : {})),
  ...Array.from({ length: 12 }, (_, i) => line(`t${i}`, 0, i ? {} : { needs: "measure the hall", desk: true }))] })) };
// Messages that name a topic and a card: those words are links
const named = { ...talked, projects: talked.projects.map((p) => (p.project !== "bandroom" ? p : { ...p, quick: [line("n0", 0, { text: "Is “paint” done? - and Which colour for the walls?", reply: "# The topic broken-one waits. [not a link](https://box.example) `code`" })] })) };
// A long talk beside as many topics as a long project has: every line of it is looked through for their names
const manyNames = { ...talked, projects: talked.projects.map((p) => (p.project !== "bandroom" ? p : { ...p, topics: [...p.topics, ...Array.from({ length: 150 }, (_, i) => ({ ...p.topics[0], id: `mn${i}`, name: `made-up-${i}`, title: `The made-up thing ${i}`, state: "done", cards: [], sessions: [] }))],
  quick: Array.from({ length: 8 }, (_, n) => line("long", n, { reply: Array.from({ length: 14 }, (_, k) => `A plain line of a reply, with the made-up thing ${k * 9} and more ordinary words after it.`).join("\n") })) })) };
const talksMany = { ...talked, projects: talked.projects.map((p) => (p.project !== "bandroom" ? p : { ...p, quick: Array.from({ length: 200 }, (_, i) => line(`m${i}`, 0)) })) };
const severalOpen = { ...topics, projects: topics.projects.map((p) => ({ ...p, topics: p.topics.map((t) => (t.name === "worker-repairs" ? { ...t, sessions: busy } : t)) })) };
const topicStates = {
  "talks-many": topicked({ data: talksMany, proj: "bandroom", folds: ["talks:bandroom"] }), // far over 100 talks, unfolded: within Herdr's draw time
  "live-sessions": topicked({ data: severalOpen, proj: "bandroom" }),
  list: topicked(), "done-shown": topicked({ folds: ["done:bandroom"] }), loading: topicked({ data: null }), unread: topicked({ data: null, error: away }), "old-list": topicked({ error: away }),
  empty: topicked({ data: { ...topics, projects: [], loose: [] } }), "whose-empty": topicked({}, { whose: { kind: "area", value: "family" } }), whose: topicked({}, { whose: bandroom, picking: true }),
  "todoist-away": topicked({ data: { ...topics, tasks_as_of: "2026-12-21T11:40" } }), "todoist-never": topicked({ data: { ...topics, tasks_as_of: "never" } }), "without-gi": topicked({}, { data: null, error: "gi: can't read the record" }),
  many: topicked({ data: { ...topics, projects: manyProjects }, folds: ["done:p0"] }), "saved-shape": topicked({ data: glanceShape }),
  "project-nothing-open": topicked({ data: { ...topics, lines: [...topics.lines, { project: "attic", area: null, name: "attic", rest: "nothing", first: "", side: "1 put off", ids: [] }] }, proj: "attic" }), "project-none": topicked({ proj: "" }), "project-sessions-only": topicked({ proj: "global-inbox", folds: ["earlier:project:global-inbox"] }), "project-earlier": topicked({ folds: ["earlier:project:bandroom"] }),
  "project-second-card": topicked({}, { pick: "c:q:bandroom:rail" }),
  ...Object.fromEntries([...names, "gone"].map((n) => [`open-${n}`, topicked({ open: n, folds: [`earlier:topic:${n}`] }, { pick: n === "paint" ? "c:q:bandroom:colour" : null })])),
  "open-loose": topicked({ open: "card:demo:loose" }), "open-loose-gone": topicked({ open: "card:no:such" }),
  "open-items": { word: "topics", data: real, status, topics: withItems() },
  "open-items-pressed": { word: "topics", data: real, status, topics: withItems({ "github:example/garden#1": { busy: "Closing…" }, "github:example/garden#2": { words: "Closed.", undo: { ref: "github:example/garden#2", what: "reopen", version: "v2" } } }) },
  "cards-open-items": { word: "topics", cards: true, data: real, status, topics: withItems() },
  "open-busy": topicked({ open: "paint", busy: "topic" }), "open-refused": topicked({ open: "paint" }, { notice: "a card of it is still open: “x”. Answer it first" }), "open-second-card": topicked({ open: "paint" }, { pick: "c:q:bandroom:quote" }),
  "open-card-busy": topicked({ open: "paint" }, { pick: "c:q:bandroom:colour", busy: { "bandroom:colour": "answer" } }), "open-cards-unread": topicked({ open: "paint" }, { data: { ...real, cards: null, failed: { cards: away } }, pick: "c:q:bandroom:colour" }),
  "search": { word: "needs", data: real, status, search: "sand it", topics: { data: topics } }, "search-topic": { word: "needs", data: real, status, search: "sand it", pick: "p:next-one", topics: { data: topics } },
};
const deadlines = {
  picked: { word: "tasks", data: withBoard, status, pick: "b:t1001" }, sorted: { word: "tasks", data: withBoard, status, views: table({ filters: [], by: "none", sort: "deadline" }) },
  grouped: { word: "tasks", data: withBoard, status, views: table({ filters: [["deadline", "2026-12-25"]], by: "deadline", sort: "rank" }) },
};
// the column: one thing at a time
const column = (more) => ({ column: true, data: withBoard, status, ...more });
const columnStates = {
  "talk-lines": column({ topics: { data: talked, proj: "bandroom" } }), talk: column({ topics: { data: talked, proj: "bandroom", open: "talk:t0" } }), "talk-long": column({ topics: { data: talked, proj: "bandroom", open: "talk:long" } }),
  "talk-many-names": column({ topics: { data: manyNames, proj: "bandroom", open: "talk:long" } }),
  "talk-names": column({ topics: { data: named, proj: "bandroom", open: "talk:n0" } }),
  projects: column({ topics: { data: topics } }), all: column({ inside: true, topics: { data: topics } }), project: column({ topics: { data: topics, proj: "bandroom" } }),
  topic: column({ topics: { data: topics, open: "paint" } }), card: column({ pick: "c:q:bandroom:colour" }), plan: column({ pick: "c:q:global-inbox:plan-49" }),
  tasks: column({ word: "tasks", topics: { data: topics } }), task: column({ word: "tasks", pick: "b:t1001" }), messages: column({ word: "messages", data: { ...withBoard, said } }),
  message: column({ word: "messages", data: { ...withBoard, said }, pick: `m:g:${said.agents[0].id}` }), search: column({ search: "a" }),
  mail: column({ word: "mail", mail: { data: answer(ITEMS), at: now, fresh: true } }), email: column({ word: "mail", mail: { data: answer(ITEMS), at: now, fresh: true, pick: "bank" } }),
};
// A Mac with no server in its settings: no Mail, no add box, no task list but the agents' own
const alone = (more = {}) => ({ alone: true, word: "topics", data: { ...real, cards: { ...cards, items: [], snoozed: [] } }, status, topics: { data: topics }, ...more });
const nothing = { questions: [], queue: [], cards: { front_desk: {}, projects: [], items: [], snoozed: [] }, board: null, failed: {} };
const aloneStates = {
  empty: alone({ data: nothing, topics: { data: { ...topics, projects: [], lines: [], loose: [] } } }), "empty-tasks": alone({ data: nothing, word: "tasks" }), projects: alone(),
  project: alone({ topics: { data: topics, proj: "bandroom" } }), topic: alone({ topics: { data: topics, open: "paint" } }), tasks: alone({ word: "tasks" }), messages: alone({ word: "messages" }),
  search: alone({ search: "a" }), mail: alone({ word: "mail" }), column: alone({ column: true }), "column-project": alone({ column: true, topics: { data: topics, proj: "bandroom" } }), "column-tasks": alone({ column: true, word: "tasks" }),
};
const scenarios = {
  ...Object.fromEntries([["short", 0], ["long", 1600], ["most", 12000]].flatMap(([k, size]) => [["", false], ["-open", true]].flatMap(([o, open]) => [["", {}], ["-narrow", { narrow: true, column: true }]].map(([w, more]) => [`lookup-${k}${o}${w}`, lookupShown(size, open, more)])))),
  ...Object.fromEntries(Object.entries(aloneStates).map(([k, v]) => [`alone-${k}`, v])),
  ...Object.fromEntries(Object.entries(columnStates).map(([k, v]) => [`column-${k}`, v])),
  ...Object.fromEntries(Object.entries(messages).map(([k, v]) => [`messages-${k}`, v])),
  ...Object.fromEntries(Object.entries(deadlines).map(([k, v]) => [`deadline-${k}`, v])),
  ...Object.fromEntries(Object.entries(topicStates).map(([k, v]) => [`topics-${k}`, v])),
  ...Object.fromEntries(Object.entries({
    search: { search: "a", board }, "search-nothing": { search: "qqqqqq", board }, "search-picked": { search: "a", board, pick: "c:q:bandroom:colour" },
    "search-one-group": { search: "a", board, kind: "Tasks" }, "search-many": { search: "e", board, said: manySaid(400, long), word: "tasks" }, "search-most": { search: "a", board, said: manySaid(400, long) },
    "search-from-mail": { search: "a", word: "mail", board }, "search-no-board": { search: "a" },
    "search-plan-unread": { search: "a", board, plans: { "rec-x": { error: "that plan is private" } } },
  }).map(([k, { board: b, said: s = said, word = "needs", ...more }]) => [k, { word, data: { ...real, ...(b && { board: b }), said: s }, status, ...more }])),
  "not-right": talk({ word: "needs", pick: "m:s:fin" }, { said: { ...said, mine: { ...said.mine, finished: [{ ...said.mine.messages[0], id: "fin", kind: "report", asks: true, result: long, left: long, text: long }] } } }),
  "not-right-told": talk({ word: "needs", pick: "m:s:fin", told: { pick: "m:s:fin", words: "No front desk is open. It gets your words when it opens." } }, { said: { ...said, mine: { ...said.mine, finished: [{ ...said.mine.messages[0], id: "fin", kind: "report", asks: true, result: "Done", left: "nothing" }] } } }),
  "waiting-for-reply": { word: "needs", data: { ...real, cards: waits }, status, pick: "c:q:bandroom:colour" },
  "waiting-for-reply-only": { word: "needs", data: { ...real, questions: [], cards: { ...waits, items: waits.items.filter((i) => i.waits_for_reply) } }, status },
  ...Object.fromEntries([["card-send", sendOne], ["card-send-two", sendTwo], ["card-heard", heard]].map(([name, c]) => [name, { word: "needs", pick: "c:q:bandroom:quote", data: { ...real,
    cards: { ...cards, items: cards.items.map((i) => (i.id === "q:bandroom:quote" ? { ...i, ...c, actions: ["answer", "change", "talk", "snooze", "pics"] } : i)) } }, status }])), 
  "card-change": { word: "needs", data: { ...real, cards: { ...cards, items: cards.items.map((i) => (i.id === "q:bandroom:quote" ? { ...i, ask: "choose", choices: ["Approve", "No"], actions: [...i.actions, "see"],
    text: `**Label: may this small change go in?** The label now reads Oven.\nWhy: It is the oven.\n1 file and 2 lines. The tests passed.\nYour yes is for room/label at 9fccbd3be8 only, and another session reviews it before it goes in.` } : i)) } }, status, pick: "c:q:bandroom:quote" },
  "card-busy": { word: "needs", data: real, status, pick: "c:q:bandroom:colour", busy: { "bandroom:colour": "answer" } },
  "card-other-busy": { word: "needs", data: real, status, pick: "c:q:bandroom:quote", busy: { "bandroom:colour": "answer" } },
  ...Object.fromEntries(Object.entries(mixStates).map(([k, v]) => [`mix-${k}`, v])),
  ...Object.fromEntries(Object.entries(mails).map(([k, v]) => [`mail-${k}`, v])),
  list: { word: "needs", data: real, status },
  tasks: { word: "tasks", data: real, status },
  "picked-agent-question": { word: "needs", data: real, status, pick: asks("q-long"), thread: shape("gi-show") },
  "picked-finished-words": { word: "needs", data: real, status, pick: asks("20261220-mac-928e8dc9"), thread: shape("gi-show") },
  "picked-task": { word: "tasks", data: real, status, pick: "t:t2" },
  "picked-gone": { word: "needs", data: real, status, pick: "q:no-such" },
  "card-choose": { word: "needs", data: real, status, pick: "c:q:bandroom:colour" },
  "card-yesno": { word: "needs", data: real, status, pick: "c:q:bandroom:quote" },
  "card-todo": { word: "needs", data: real, status, pick: "c:q:bandroom:try" },
  "card-free-long": { word: "needs", data: real, status, pick: "c:q:bandroom:free" },
  "card-plan": { word: "needs", data: real, status, pick: "c:q:global-inbox:plan-49" },
  "card-task": { word: "needs", data: real, status, pick: "c:t:t9101" },
  "card-task-snooze-choices": { word: "needs", data: real, status, pick: "c:t:t9101", snoozing: true },
  "card-step": { word: "needs", data: real, status, pick: "c:t:t9103" },
  "card-task-more": { word: "needs", data: real, status, pick: "c:t:t9101", moreCard: "c:t:t9101" },
  "card-task-more-column": { word: "needs", column: true, narrow: true, data: real, status, pick: "c:t:t9101", moreCard: "c:t:t9101" },
  "board-task-more": { word: "tasks", data: withBoard, status, pick: "b:t1002", moreCard: "b:t1002" },
  "card-request": { word: "needs", data: family, status, pick: "c:t:t9101" },
  "board-request": { word: "tasks", data: familyBoard, status, pick: "b:t1002" },
  "card-stopped": { word: "needs", data: real, status, pick: "w:a1", herdr: stopped },
  "prompt-permission": { word: "needs", data: real, status, pick: "w:a1", herdr: stopped, prompts: asksLeave, asked: { pick: "w:a1", is: "f1" } },
  "prompt-permission-column": { word: "needs", column: true, narrow: true, data: real, status, pick: "w:a1", herdr: stopped, prompts: asksLeave, asked: { pick: "w:a1", is: "f1" } },
  "prompt-permission-new": { word: "needs", column: true, narrow: true, data: real, status, pick: "w:a1", herdr: stopped, prompts: asksLeave },
  "prompt-choice": { word: "needs", data: real, status, pick: "w:a1", herdr: stopped, prompts: asksWhich },
  "prompt-choice-column": { word: "needs", column: true, narrow: true, data: real, status, pick: "w:a1", herdr: stopped, prompts: asksWhich },
  "prompt-chat": { word: "needs", data: real, status, pick: "w:a1", herdr: rests("done"), prompts: asksChat },
  "prompt-chat-column": { word: "needs", column: true, narrow: true, data: real, status, pick: "w:a1", herdr: rests("done"), prompts: asksChat },
  "prompt-error-column": { word: "needs", column: true, narrow: true, data: real, status, pick: "w:a1", herdr: rests("error"), prompts: asksOn },
  "prompt-many": { word: "needs", data: real, status, pick: "w:a1", herdr: stopped, prompts: asksMany },
  "stopped-column": { word: "needs", column: true, narrow: true, data: real, status, herdr: stopped },
  "card-gone": { word: "needs", data: real, status, pick: "c:t:nope" },
  "card-notice": { word: "needs", data: real, status, pick: "c:t:t9101", notice: "task-session: nothing to hide: that card is gone" },
  "cards-failed": { word: "needs", data: { ...real, cards: null, failed: { cards: "task-session cards exited 1: Todoist is not answering" } }, status },
  "questions-failed": { word: "needs", data: { ...real, questions: null, failed: { questions: "gi: can't read the record: line 4 does not parse" } }, status },
  "both-failed": { word: "needs", data: { questions: null, queue: null, cards: null, failed: { questions: "x", queue: "x", cards: "y" } }, status },
  "cards-off": { word: "needs", data: { ...real, cards: null }, status },
  "tasks-board": { word: "tasks", data: withBoard, status, herdr: there },
  "tasks-board-small": { word: "tasks", data: lone, status },
  "tasks-filtered": { word: "tasks", data: withBoard, status, views: table({ filters: [["context", "phone"]], by: "state", sort: "priority" }) },
  "tasks-filtered-nothing": { word: "tasks", data: withBoard, status, views: table({ filters: [["context", "phone"], ["minutes", 10], ["area", "family"], ["state", "doing"]], by: "none", sort: "rank" }) },
  "tasks-done-filter": { word: "tasks", data: withBoard, status, views: table({ filters: [["state", "done"]], by: "area", sort: "rank" }) },
  "tasks-sorted-by-title": { word: "tasks", data: withBoard, status, views: table({ filters: [], by: "none", sort: "title" }), pick: "b:t1004" },
  "tasks-sorted-by-state": { word: "tasks", data: withBoard, status, views: table({ filters: [], by: "none", sort: "state" }), pick: "b:t1002" },
  "tasks-whose-project": { word: "tasks", data: withBoard, status, whose: { kind: "project", value: "project:bandroom" } },
  "task-picked": { word: "tasks", data: withBoard, status, pick: "b:t1002" },
  "task-picked-backlog": { word: "tasks", data: withBoard, status, pick: "b:t1000" },
  "task-picked-done": { word: "tasks", data: withBoard, status, views: table({ filters: [["state", "done"]], by: "state", sort: "rank" }), pick: "b:t1039" },
  "task-closing": { word: "tasks", data: withBoard, status, pick: "b:t1002", closing: { t1002: 1 } },
  ...Object.fromEntries(["priority", "minutes", "context", "area", "project", "due", "topic", "agent"].map((k) => [`task-changing-${k}`, { word: "tasks", data: withBoard, status, pick: "b:t1002", changing: k }])),
  "task-tick-waits": { word: "tasks", data: withBoard, status: { ...status, ticks: [{ task: "t1", ref: "t1002", state: "waiting" }] }, pick: "b:t1002" },
  "task-tick-unsure": { word: "tasks", data: withBoard, status: { ...status, ticks: [{ task: "t1", ref: "t1002", state: "unsure" }] }, pick: "b:t1002" },
  "agent-card-closing": { word: "needs", data: real, status, pick: asks("20261220-mac-928e8dc9"), closing: { "gi:t1": 1, "gi:t2": 1, "gi:t3": 1 } },
  "task-notice": { word: "tasks", data: withBoard, status, pick: "b:t1002", notice: "Todoist can't be reached, so nothing is written to it. Refresh first." },
  "todoist-down-last-list": { word: "tasks", data: { ...withBoard, failed: { board: "task-session board exited 1: No route to host" }, boardAge: 7 * 60000 }, status },
  "todoist-down-never-read": { word: "tasks", data: { ...real, failed: { board: "task-session board exited 1: No route to host" } }, status },
  // What a narrowed list of all tasks leaves out, and 200 tasks: fifty lines, and all opened
  "tasks-place-time": { word: "tasks", data: withBoard, status, views: table({ filters: [["context", "phone"], ["minutes", 20]], by: "state", sort: "rank" }) },
  "tasks-200": { word: "tasks", data: { ...real, board: makeBoard(200) }, status, topics: { data: topics } },
  "tasks-200-open": { word: "tasks", data: { ...real, board: makeBoard(200) }, status, topics: { data: topics }, pick: "b:t1002", unfolded: { all: 200 } },
  "add-box-said": { word: "tasks", data: withBoard, status, added: [{ text: "Buy a new hose", said: "Saved. Sorting, about 2 min." }, { text: "Call Sam", said: "Not saved: no text", bad: true }] },
  "task-merged-agent": { word: "tasks", data: { ...real, board: { ...board, columns: { ...board.columns, todo: [{ ...board.columns.todo[0], id: "tref" }, ...board.columns.todo] } }, queue: queue.map((t, i) => (i === 0 ? { ...t, attrs: { ...t.attrs, ref: "tref" } } : t)) }, status },
  error: { word: "needs", data: null, error: "gi: can't read the record: line 4 does not parse" },
  "error-over-list": { word: "needs", data: real, status, error: "gi questions exited 1", notice: "2 is already answered: yes" },
  empty: { word: "needs", data: { questions: [], queue: [], cards: { ...cards, items: [], snoozed: [] }, failed: {} }, status: { ...status, queue: null, task: null } },
  "empty-but-snoozed": { word: "needs", data: { questions: [], queue: [], cards: { ...cards, items: [] }, failed: {} }, status: { ...status, queue: null, task: null } },
  "empty-tasks": { word: "tasks", data: { questions: [], queue: [], cards: null, failed: {} }, status: { ...status, queue: null, task: null } },
  loading: { word: "needs", data: null },
  "whose-all-session": { word: "needs", data: real, status, herdr: there },
  "whose-area": { word: "needs", data: real, status, whose: home, herdr: there },
  "whose-project-tasks": { word: "tasks", data: real, status, whose: bandroom, herdr: there },
  "whose-project-needs": { word: "needs", data: real, status, whose: { kind: "project", value: "project:garden" }, herdr: there },
  "whose-empty": { word: "needs", data: real, status, whose: { kind: "project", value: "project:nowhere" }, herdr: there },
  "whose-empty-tasks": { word: "tasks", data: real, status, whose: { kind: "area", value: "work" }, herdr: there },
  "whose-picked-card-hidden": { word: "needs", data: real, status, whose: bandroom, pick: asks("q-job"), herdr: there },
  "whose-picked-card-shown": { word: "needs", data: real, status, whose: bandroom, pick: "c:q:bandroom:colour", herdr: there },
  "picker-row": { word: "needs", data: real, status, picking: true, herdr: there },
  "picker-row-area-picked": { word: "needs", data: real, status, picking: true, whose: home, herdr: there },
  "picker-row-no-cards": { word: "needs", data: { ...real, cards: null }, status, picking: true, herdr: there },
  "popup-menu": { menu: { options: lib.whoseOptions(real), current: lib.ALL } },
  "popup-menu-area-picked": { menu: { options: lib.whoseOptions(real, home), current: home } },
  "popup-menu-no-cards": { menu: { options: lib.whoseOptions({ ...real, cards: null }), current: lib.ALL } },
  "session-ended": { word: "needs", data: real, status, herdr: herdr(tab("t1", 1, "front desk"), tab("t3", 3, "Needs me", true)), came: "t2" },
  "session-ended-notice": { word: "needs", data: real, status, herdr: herdr(tab("t3", 3, "Needs me", true)), came: "t2", notice: lib.sessionButton([], "t2").ended },
  "session-none": { word: "needs", data: real, status, herdr: herdr(tab("t3", 1, "Needs me", true)) },
  "session-unnamed-tab": { word: "needs", data: real, status, herdr: { own: "t3", spaces: [{ id: "s1", name: "mynotes", active: true, tabs: [{ ...tab("t1", 1, "1"), named: false }, tab("t3", 2, "Needs me", true)] }] } },
};

// Needs you as one list: 13 of one project beside one of another, and as much as it has to draw at once.
const card = (i, project = "bandroom") => ({ id: `q:${project}:${i}`, kind: "question", project: `project:${project}`, needs: true, title: project, text: `${i} ${long}`, key: `${project}:${i}`,
  ask: "yesno", choices: [], actions: ["answer", "talk", "snooze"], thread: [], at: new Date(now - i * 3600000).toISOString() });
const report = (i, project = "bandroom") => ({ id: `r${i}`, at: new Date(now - i * 600000).toISOString(), kind: "report", asks: true, from: { name: "session", kind: "agent" }, to: { name: "front desk", kind: "agent" }, text: `${long}\n${long}`,
  about: "", key: null, task: null, project, state: "", says: "", over: false, session: null, came: null, result: `${i} ${long}`, left: long });
const reports = (n, spread = 1) => Array.from({ length: n }, (_, i) => report(i, spread === 1 ? "bandroom" : `made-up-${i % spread}`));
const one = (items, finished, more = {}) => ({ word: "needs", status, data: { questions: [], queue: [], cards: { ...cards, items }, failed: {}, said: { mine: { me: "jordy", messages: said.mine.messages, finished }, agents: [], failed: {} } }, ...more });
const thirteen = [...Array.from({ length: 13 }, (_, i) => card(i)), card(0, "garden")];
const sixty = Array.from({ length: 60 }, (_, i) => card(i));
// 100 lines: Herdr's time limit stops a draw of a few hundred, and a press opens only 50 more
const all = { "group:Bandroom remodel": 50, "fin:Bandroom remodel": 50, answered: 50, off: 50 };
Object.assign(scenarios, {
  "one-13-and-1": one(thirteen, reports(3)),
  "one-200-finished-60-cards": one(sixty, reports(200), { unfolded: all }),
  "one-50-finished-50-projects": one(sixty.slice(0, 50).map((c, i) => ({ ...c, project: `project:made-up-${i}` })), reports(50, 50), { unfolded: all }),
  "one-500-finished": one(sixty, reports(500), { unfolded: all }),
  "one-report-card": one([], reports(3), { pick: "m:s:r0", past: true }),
  "one-hiding": one(thirteen, reports(3), { whose: bandroom }),
  "one-linked-answered": one(thirteen, [], { linked: { words: `Already answered: “${long}”\n${long}` } }),
  "one-linked-put-off": one(thirteen, [], { linked: { words: "That card is put off until 2999-01-02.\nPaint it?", off: "q:demo:paint" } }),
  "one-hiding-open": one(thirteen, reports(3), { whose: bandroom, picking: true }),
  "one-popup-filter": one(thirteen, [], { picking: true, popup: true }),
});

// 30 projects, 60 topics and 60 cards on the two sides at once, and a project's page with 150 tasks
const full = (() => {
  const projects = Array.from({ length: 30 }, (_, n) => ({ ...topics.projects[0], project: `p${n}`, topics: Array.from({ length: 2 }, (_, i) => ({ ...topics.projects[0].topics[(n + i) % 8], name: `n${n}-${i}`, line: long, cards: [] })) }));
  const items = Array.from({ length: 60 }, (_, i) => card(i, `p${i % 30}`));
  const lines = projects.map((p, n) => ({ project: p.project, area: null, name: p.project, rest: ["stopped", "works", "planned"][n % 3], first: long, side: "1 of 8 done", ids: items.filter((_, i) => i % 30 === n).map((c) => c.id) }));
  return { data: { questions: [], queue: [], cards: { ...cards, items }, failed: {} }, glance: { ...topics, projects, lines, loose: topics.loose } };
})();
const open60 = Object.fromEntries(Array.from({ length: 30 }, (_, i) => [`group:p${i}`, 50]));
const fullState = (more = {}, proj = null) => ({ word: "topics", status, data: full.data, topics: { data: full.glance, ...(proj && { proj }) }, ...more });
Object.assign(scenarios, {
  "full-all": fullState(), "full-all-open": fullState({ unfolded: { ...open60, "st:stopped": true, "st:works": true, "st:planned": true } }), "full-project": fullState({}, "p0"),
  "full-project-tasks": { word: "topics", status, data: withBoard, topics: { data: topics, proj: "bandroom" } },
  "full-project-backlog": { word: "topics", status, data: withBoard, unfolded: { "back:bandroom": 50 }, topics: { data: topics, proj: "bandroom" } },
  "full-area": { word: "topics", status, data: withBoard, topics: { data: topics, proj: "area:home" } },
  "full-task-open": { word: "topics", status, data: withBoard, pick: "b:t1000", topics: { data: topics, proj: "bandroom" } },
});

// A plan's card by its parts
const planId = "q:global-inbox:plan-49", planLine = `c:${planId}`;
const planned = { ...real, cards: { ...cards, items: cards.items.map((i) => (i.id === planId ? { ...i, record: "r1", asked_by: "11111111-2222-3333-4444-555555555555" } : i)) } };
const written = "## Parts\n### The wall\nStrip it.\n### The floor\nSand it.\n\n| What | Sum |\n|---|---|\n| paint | 40 |\n\n<b>not bold</b>\n## Choices\n### Which colour?\n- red (recommended)\n- blue\n## Notes\nThe roof waits.";
const planCard = (got, more = {}) => ({ word: "needs", data: planned, status, pick: planLine, plans: { r1: got }, ...more });
const marks = { [planLine]: { parts: { "The floor": { mark: "Change", sig: "x", words: "oil it too" }, "Gone part": { mark: "Ask", sig: "x", words: "why?" } }, picks: { "Which colour?": "blue" } } };
Object.assign(scenarios, {
  "plan-parts": planCard({ plan: written, before: written }), "plan-marked-open": planCard({ plan: written, before: null }, { marks, folds: ["r1:1", "r1:rest"] }),
  "plan-loading": planCard(undefined, { plans: {} }), "plan-error": planCard({ error: "there is no note '07-x'" }), "plan-whole-30k": planCard({ plan: "| a | b |\n|---|---|\n" + "| one long cell of made-up words | two |\n".repeat(750) }),
  "plan-parts-30k-open": planCard({ plan: big(60) }, { folds: ["r1:0", "r1:1", "r1:2"] }), "plan-200-parts": planCard({ plan: big(200) }),
  "plan-in-topic": { word: "topics", data: planned, status, pick: planLine, plans: { r1: { plan: written } }, topics: { data: { ...topics, projects: [{ ...topics.projects[0], topics: [{ ...topics.projects[0].topics[0], name: "p", cards: [{ id: planId, needs: true, text: "Plan" }] }] }] }, open: "p" } },
});

// A topic's page as full as it gets (ten of each shown, all shown), the topics with news, and what names no topic
const pageOf = (n, more = {}) => ({ next: long, waits: "your answer", since: "2026-12-01T09:00:00-06:00", new: n, new_at: "2026-12-21T11:19:00-06:00",
  answers: Array.from({ length: n }, (_, i) => ({ id: `a${i}`, about: long, text: long, at: "2026-12-21T11:19:00-06:00" })),
  came: Array.from({ length: n }, (_, i) => ({ id: `r${i}`, kind: "report", text: long, left: long, at: "2026-12-21T11:19:00-06:00" })), ...more });
const pagedData = { ...topics, projects: topics.projects.map((p) => ({ ...p, topics: p.topics.map((t) => ({ ...t, page: pageOf(t.name === "paint" ? 60 : 1) })) })),
  answers: Array.from({ length: 800 }, (_, i) => ({ id: `x${i}`, about: long, text: `sand it ${i}`, at: "2026-12-21T11:19:00-06:00", project: "bandroom", topic: i % 2 ? "paint" : null, title: "paint" })),
  off: { bandroom: { total: 900, reports: Array.from({ length: 30 }, (_, i) => ({ id: `o${i}`, text: long, at: "2026-12-21T11:19:00-06:00" })) } } };
const paged = (view = {}, top = {}) => ({ word: "topics", data: real, status, topics: { data: pagedData, ...top }, ...view });
// A description, what was written there in each of its states, and a note open under its line
const writtenThere = (id, more) => ({ id, text: long, at: "2026-12-21T11:19:00-06:00", state: "done", why: "", reply: "", reply_at: null, needs: "", ...more });
const talkData = { ...pagedData, projects: pagedData.projects.map((p) => ({ ...p, topics: p.topics.map((t) => (t.name !== "paint" ? t : { ...t, description: `${long} ${long}`, notes: ["long-note"],
  page: pageOf(2, { talk: [writtenThere("s1", { reply: `${long}\n\n${long}`, reply_at: "2026-12-21T11:20:00-06:00" }), writtenThere("s2", { state: "none", why: long }), writtenThere("s3", { state: "way" }),
    writtenThere("s4", { reply: long, reply_at: "2026-12-21T11:21:00-06:00", needs: long })] }) })) })) };
// A topic where much was asked, each question a talk of its own
const manyTalks = { ...pagedData, projects: pagedData.projects.map((p) => ({ ...p, topics: p.topics.map((t) => (t.name !== "paint" ? t : { ...t,
  page: pageOf(2, { talk: Array.from({ length: 60 }, (_, i) => ({ ...line(`m${i}`, 1), id: `m${i}`, talk: `m${i}` })) }) })) })) };
const talking = (more) => topicked({ data: talkData, open: "paint", ...more });
Object.assign(scenarios, { "page-full": paged({}, { open: "paint" }), "page-all": paged({}, { open: "paint", folds: ["answers:paint", "came:paint"] }),
  "page-news": paged({}, { open: "paint", news: true }),
  "page-talk": talking({}), "page-talk-names": topicked({ data: named, open: "talk:n0", proj: "bandroom" }), "page-many-talks": topicked({ data: manyTalks, open: "paint" }), "page-talk-sending": talking({ sending: { name: "paint", text: long } }), "page-note": talking({ reading: { key: "paint/long-note", text: `${long}\n\n`.repeat(150) } }), "page-off": paged({}, { proj: "bandroom", folds: ["off:bandroom"], putting: "x0" }),
  "page-search": { ...paged(), word: "needs", search: "sand it", pick: "a:x1" }, "page-search-loose": { ...paged(), word: "needs", search: "sand it", pick: "a:x0" } });
// The box on a project's page with its quick questions, "More" on a topic, a changed answer, a session put in a
// project, an answer held back, and a plan's part with its old words
const quickData = { ...pagedData, projects: pagedData.projects.map((p) => (p.project === "bandroom" ? { ...p, quick: [writtenThere("q1", { reply: long, reply_at: "2026-12-21T11:20:00-06:00" }), writtenThere("q2", { state: "none", why: long })] } : p)),
  lines: [...pagedData.lines, ...Array.from({ length: 30 }, (_, i) => ({ project: `made-up-${i}`, area: null, name: `${long.slice(0, 60)}${i}`, rest: "tasks", first: "", side: "" }))] };
Object.assign(scenarios, {
  "box-project": topicked({ data: quickData, proj: "bandroom" }), "box-file": topicked({ data: quickData, proj: "bandroom", putting: "s:s-loose" }),
  "topic-more": paged({}, { open: "next-one", more: "next-one" }),
  "topic-room": topicked({ open: "next-one", more: "next-one", data: { ...pagedData, projects: pagedData.projects.map((p) => ({ ...p, topics: p.topics.map((t) => (t.name === "next-one" ? { ...t, state: "planned", room: "waits", line: "Starts by itself when there is room · waits 3 days" } : t)) })) } }), "topic-change": paged({}, { open: "paint", changing: "a5" }),
  "plan-was": planCard({ plan: written, before: written.replace("Sand it.", "Leave it.") }, { folds: ["r1:1:was"] }) });


// All projects' views, with twice a real day: Herdr stops a draw that takes too long
const shownViews = [{ ...plain, name: "Mine", status: "needs" }, { ...plain, name: "Late", due: "today" }, { ...plain, name: "Plans", status: "needs", step: "plan" }, { ...plain, name: "Topics", what: "topic", show: "last", group: "none", order: "new" },
  { ...plain, name: "Everything", group: "status" }, { ...plain, name: "At home", place: "home" }, { ...plain, name: "None", what: "try", area: "family" }, { ...plain, name: fifteen.name, what: "task", area: "home", minutes: 15 }];
const fullDay = { ...real, board: makeBoard(200, { today: lib.localToday() }), said: heard, cards: { ...cards, items: [...cards.items, ...Array.from({ length: 60 }, (_, n) => ({ ...cards.items[0], id: `q:many:${n}`, key: `many:${n}`, text: long }))] } };
const doubleDay = { ...fullDay, board: makeBoard(400, { today: lib.localToday() }), cards: { ...fullDay.cards, items: [...fullDay.cards.items, ...fullDay.cards.items.map((i) => ({ ...i, id: `${i.id}-2`, key: i.key && `${i.key}-2` }))] } };
const fullTopics = { ...topics, projects: topics.projects.map((p, i) => (i ? p : { ...p, topics: Array.from({ length: 90 }, (_, n) => ({ ...p.topics[n % p.topics.length], id: `n${n}`, name: `n${n}`, title: long })) })) };
const viewed = (on, more = {}, views = {}) => ({ word: "topics", data: fullDay, status, topics: { data: fullTopics }, views: { list: shownViews, on, ...views }, ...more });
// Move in the queue, with many planned topics
const queueView = { ...plain, name: "Queue", what: "topic", group: "queue" };
const movedTopics = { ...topics, projects: topics.projects.map((p, i) => (i ? p : { ...p, topics: Array.from({ length: 60 }, (_, n) => ({ ...p.topics[0], id: `t-${n}`, name: `t-${n}`, title: long, state: n % 9 ? "planned" : "blocked", place: n, waiting: n % 9 ? undefined : { why: "", on: long, until: null }, time: { words: "", walk: [0, 2, 3, 2] } })) })) };
Object.assign(scenarios, {
  "queue-move": { word: "topics", data: fullDay, status, topics: { data: movedTopics }, views: { list: [queueView], on: "Queue", move: { was: ["t-0"], ops: [["t-50", "top"], ["t-10", "up"]], pages: 1 } } },
  "queue-moving": { word: "topics", data: fullDay, status, topics: { data: movedTopics }, views: { list: [queueView], on: "Queue", move: { was: null, ops: [["t-50", "top"]], pages: 1 } } },
});
// The desk's line-up: what runs, the steps of one unfolded, test runs, small wishes
const upAt = Date.now() / 1000, upSteps = [{ id: "a", n: 1, name: "Step 1: The frame", done: true }, { id: "b", n: 2, name: "Step 2: The glass", done: false, work: "about 1 hour" }, { id: "c", n: 0, name: "Review", done: false, work: "about 15 min" }];
const up = (id, state, title, more) => ({ ...topics.projects[0].topics[0], id, name: id, title, state, list: state, turn: undefined, cards: [], sessions: [], steps: upSteps, place: 1, ...more });
const lineUp = { ...topics, runs: [{ kind: "tests", for: ["The window", "The door"], since: upAt - 300, usual: 14 }, { kind: "queued", for: [], since: null, usual: 14 }], wishes: [{ project: "paint", n: 1, title: "A better brush" }, { project: "paint", n: 2, title: long }],
  projects: topics.projects.map((p, i) => (i ? { ...p, topics: [] } : { ...p, topics: [
    up("u1", "works", "The window", { sessions: [{ id: "x", name: "x", role: "impl", state: "works", step: 2 }], time: { left: "1 build left", mins: 75, due: upAt + 900, after: 30, now: { role: "build", since: upAt - 720, usual: 28, long: 40 } } }),
    up("u2", "works", long, { sessions: [{ id: "y", name: "y", role: "review", state: "works", step: 2 }], time: { left: "1 build left", mins: 75, due: upAt - 1500, after: 30, now: { role: "review", since: upAt - 2460, usual: 16, long: 20 } } }),
    up("u3", "stopped", "The door", { after: "The window", time: { left: "built and reviewed; the tests of everything, then it goes live", mins: 30 } }), up("u4", "planned", "The shelf", { time: { left: "1 build left", mins: 75 } }), up("u5", "planned", "The stairs", { place: 2 })] })) };
const upJob = (id, name, more = {}) => ({ id, name, group: "do", status: "ok", when: "30 0 * * *", press: ["run"], next: null, last: null, before: [], ...more });
const upJobs = { server: { at: upAt, failed: false, list: [upJob("a", "Order of your tasks", { running: true, since: upAt - 20, by: "you", usual: 30 }), upJob("b", long, { running: true, since: upAt - 900, by: "clock", usual: 120 }), upJob("c", "Morning note", { next: upAt + 60, usual: 20 }), upJob("d", long, { next: upAt + 120, usual: 400, status: "failed" }), upJob("e", "Sweep", { when: "*/5 * * * *" })] }, macs: [] };
lineUp.checks = [[upAt, 3], [upAt + 86400, 1]];
scenarios["queue-line-up"] = { word: "topics", jobs: { got: upJobs }, data: real, status, topics: { data: lineUp }, unfolded: { "steps:topic:u1": 3, "steps:job:a": 3, "queue:wishes": 50 }, views: { list: [queueView], on: "Queue" } };
for (const [name, more] of Object.entries({ "queue-clock": {}, "queue-clock-narrow": { narrow: true, column: true } })) scenarios[name] = { ...scenarios["queue-line-up"], ...more, topics: { data: { ...lineUp, runs: [], projects: topics.projects.map((p) => ({ ...p, topics: [] })) } }, unfolded: { "queue:clock": 50 } };
// A Start that waits for its turn, on a Mac without a server: in the Queue, on its page, and with no other beside it
const waitsIts = (id, title, begins, line) => up(id, "planned", title, { begins, line, turn: "waits", list: "planned", since: begins, place: begins, time: { left: "1 build left", mins: 75 },
  buttons: { show: [{ id: "start-off", label: "Not any more" }], more: [] } });
const turnsData = { ...lineUp, runs: [], wishes: [], projects: lineUp.projects.map((p, i) => (i ? p : { ...p, topics: [...p.topics.filter((t) => ["u1", "u4"].includes(t.id)),
  waitsIts("w1", "Opening hours", upAt - 600, "after The window: both change garden-shop"), waitsIts("w2", long, upAt - 500, "when there is room: 2 work now"),
  waitsIts("w3", "The gate", upAt - 400, `after ${long}: both change garden-shop. That one stopped with something left`)] })) };
const turnsShown = (more = {}) => ({ word: "topics", data: real, status, topics: { data: turnsData }, views: { list: [queueView], on: "Queue" }, ...more });
Object.assign(scenarios, { "queue-begins": turnsShown(), "queue-begins-narrow": turnsShown({ narrow: true, column: true }), "topic-begins": { word: "topics", data: real, status, topics: { data: turnsData, open: "w1" } } });
const manyViews = [...shownViews, ...Array.from({ length: 30 }, (_, n) => ({ ...plain, name: `${long.slice(0, 70)}${n}` }))];
const drafted = (draft, shaping = { box: "filter" }, more = {}, on = "") => viewed(on, more, { draft: { ...plain, ...draft }, shaping }); // picked, and not kept
const undoable = { words: "“Mine” is changed.", back: [] };
Object.assign(scenarios, { "views-none-pressed": viewed(""), ...Object.fromEntries(shownViews.slice(0, 7).map((v) => [`views-${v.name.replace(" ", "-").toLowerCase()}`, viewed(v.name)])),
  "views-narrow": viewed("Topics", { narrow: true }), "views-more": viewed("Everything", { unfolded: { view: 200 } }), "views-double": viewed("Everything", { data: doubleDay }), "views-double-none": viewed("", { data: doubleDay }), "views-unread": viewed("", {}, { list: null, error: away }),
  "views-many-buttons": viewed("Late", {}, { list: manyViews }), "views-of-tasks": viewed(fifteen.name, { inside: true }),
  "shape-filter": viewed("", {}, { shaping: { box: "filter" } }), "shape-topics": drafted({ what: "topic", show: "last", group: "none", order: "new" }), "shape-tasks": drafted({ what: "task" }), "shape-tasks-menu": drafted({ what: "task", place: "home" }, { box: "filter", menu: "project" }),
  "shape-changed": drafted({ status: "needs", area: "home" }, { box: "filter", menu: "status" }, {}, "Mine"), "shape-twin": drafted({ due: "today" }), "shape-kept": drafted({ what: "task", filters: [["priority", 1], ["agent", "*"]], group: "agent", order: "title" }),
  "shape-labels": drafted({ what: "task", filters: [["priority", 1]] }, { box: "filter", menu: "topic" }, { data: { ...fullDay, board: { ...fullDay.board, facets: { ...fullDay.board.facets, topics: Array.from({ length: 60 }, (_, i) => `a made-up label ${i}`) } } } }),
  "shape-outside": drafted({ what: "topic" }, { box: "filter" }, { unfolded: { outside: 50 } }), "shape-narrow": drafted({ what: "task" }, { box: "filter", menu: "project" }, { narrow: true, inside: true }), "shape-narrow-topics": drafted({ what: "topic" }, { box: "filter" }, { narrow: true, inside: true, unfolded: { outside: 50 } }),
  "shape-edit": viewed("Mine", {}, { list: manyViews, shaping: { box: "edit" } }), "shape-edit-narrow": viewed("Mine", { narrow: true, inside: true }, { list: manyViews, shaping: { box: "edit" } }), "shape-undo": viewed("Mine", {}, { shaping: { said: undoable } }), "shape-saving": viewed("Mine", { busy: { views: "view" } }),
  "shape-double": drafted({ group: "status", place: "home" }, { box: "filter", menu: "project" }, { data: doubleDay, unfolded: { outside: 50 } }), "shape-double-tasks": drafted({ what: "task" }, { box: "filter", menu: "project" }, { data: doubleDay, unfolded: { outside: 50 } }) });

// the choices with their numbers, as many as there get to be: labels over twice a day's tasks
const manyLabels = Array.from({ length: 60 }, (_, i) => `a made-up label ${i}`), labelled = { ...doubleDay, board: { ...doubleDay.board, facets: { ...doubleDay.board.facets, topics: manyLabels } } };
Object.assign(scenarios, { "shape-counted-labels": drafted({ what: "task" }, { box: "filter", menu: "topic" }, { data: labelled }), "shape-counted-what": drafted({ status: "needs" }, { box: "filter", menu: "what" }, { data: doubleDay }) });

// Details, and the list beside it with the open line marked
const longPlan = { "bandroom-plan": { plan: big(40) } }, planItem = cards.items.find((i) => i.kind === "plan"), planDay = { ...real, board, cards: { ...cards, items: cards.items.map((i) => (i === planItem ? { ...i, record: "bandroom-plan" } : i)) } };
const manyAnswers = { ...cards.items.find((i) => i.key === "bandroom:colour"), id: "q:long", key: "long", text: `${long}\n`.repeat(12), choices: Array.from({ length: 30 }, (_, n) => `${n} ${long.slice(0, 90)}`) };
const detail = (pick, more = {}) => ({ word: "topics", data: planDay, status, pick, topics: { data: topics }, ...more });
Object.assign(scenarios, { "view-details-question": detail("c:q:bandroom:colour"), "view-details-plan": detail(`c:${planItem.id}`, { plans: longPlan }), "view-details-plan-loading": detail(`c:${planItem.id}`), "view-details-task": detail("b:t1001"), "view-details-task-more": detail("b:t1001", { moreCard: "b:t1001" }),
  "view-details-long": detail("c:q:long", { data: { ...planDay, cards: { ...cards, items: [manyAnswers, ...cards.items] } } }), "view-details-gone": detail("c:q:no:such"), "view-details-none": detail(null), "view-details-loading": detail(null, { data: null }), "view-details-unread": detail(null, { data: null, error: away }),
  "view-details-linked": detail(null, { linked: { words: "It is put off.", off: "q:x" } }), ...Object.fromEntries([...names, "gone"].map((n) => [`view-details-topic-${n}`, detail(null, { topics: { data: topics, open: n, proj: "bandroom" } })])),
  "main-lit-card": viewed("", { main: true, there: { pick: "c:q:bandroom:colour" } }), "main-lit-topic": topicked({ proj: "bandroom" }, { main: true, column: true, there: { topic: "paint" } }) });
const drawDetails = (dir, state) => {
  execFileSync("cp", ["-RL", `${here}screens/view-details`, `${dir}/view-details`]); // its links as real files, as installed
  writeFileSync(`${dir}/view-details/preview.js`, `export default ${JSON.stringify(state)};\n`);
  return `${dir}/view-details`;
};

Object.assign(scenarios, { "views-topics-instead": drafted({ status: "blocked" }, {}, { data: { ...real, queue: [], board: makeBoard(0) }, topics: { data: topics } }) });

// A search that finds what was written, in 400 messages of which 100 were written on a topic, and in 90 topics' talk
const askedMine = manySaid(400, long).mine, askedSaid = { ...said, mine: { ...askedMine, messages: askedMine.messages.map((m, i) => (i % 4 ? m : { ...m, kind: "say", key: null, task: null, session: null, asked: { card: null, topic: `n${(i / 4) % 90}` } })) } };
const askedTopics = { ...fullTopics, projects: fullTopics.projects.map((p, i) => (i ? p : { ...p, topics: p.topics.map((t) => ({ ...t, page: { ...t.page, talk: Array.from({ length: 5 }, (_, n) => ({ id: `s${n}`, text: long, at: new Date(now).toISOString(), state: "done", why: "", reply: long, reply_at: new Date(now).toISOString(), needs: "" })) } })) })) };
const askedDay = { data: { ...real, board, said: askedSaid }, status, topics: { data: askedTopics } };
Object.assign(scenarios, { "search-asked": { word: "needs", search: "a", ...askedDay }, "search-asked-narrow": { word: "needs", search: "a", narrow: true, ...askedDay }, "messages-asked": { word: "messages", ...askedDay } });

// 200 topics that are done, with long sentences, half of them signed off
const overTopics = (n, of = 1) => ({ ...topics, projects: topics.projects.map((p, i) => ({ ...p, topics: i >= of ? [] : Array.from({ length: n }, (_, k) => ({ ...p.topics[0], id: `d${i}-${k}`, name: `d${i}-${k}`, title: `${k} ${long.slice(0, 120)}`, state: "done", private: false, cards: [], ended: now / 1000 - k * 60, signed: k % 2 ? now / 1000 : 0,
  came_out: k % 5 ? { text: long.slice(0, 290), see: long.slice(0, 190), at: now / 1000 - k * 60 } : null, buttons: { show: k % 2 ? [{ id: "ok-off", label: "Take the OK back" }] : [{ id: "ok", label: "OK", main: true }, { id: "not-right", label: "Not right", words: { ask: "What isn't right?", send: "Send to the front desk" } }], more: [], say: "" } })) })) });
const doneList = (more = {}, data = overTopics(200)) => viewed("Done", { topics: { data }, ...more }, { list: [...shownViews, { ...plain, name: "Done", what: "topic", status: "done", show: "last", order: "new" }] });
Object.assign(scenarios, { "done-list": doneList({}, overTopics(12)), "done-200": doneList(), "done-200-narrow": doneList({ narrow: true, inside: true, unfolded: { signed: 50 } }), "done-200-more": doneList({ unfolded: { view: 100, signed: 100 } }), "done-none": doneList({}, overTopics(0)),
  "done-box": doneList({ topics: { data: overTopics(12), wrong: "d0-0" } }), "done-box-narrow": doneList({ narrow: true, inside: true, topics: { data: overTopics(12), wrong: "d0-0" } }), "view-details-done": detail(null, { topics: { data: overTopics(12), open: "d0-0", proj: topics.projects[0].project, wrong: "d0-0" } }) });

// A done topic whose "See it" holds an address
const seen = overTopics(12);
Object.assign(seen.projects[0].topics[0], { came_out: { text: "It stands.", see: "Open https://box.example/shed.html, then **Look**", at: now / 1000 } });
Object.assign(scenarios, { "done-see": topicked({ data: seen, open: "d0-0", proj: seen.projects[0].project }), "column-done-see": column({ topics: { data: seen, open: "d0-0", proj: seen.projects[0].project } }) });

// What was decided on, with the plan's text open
const decidedRow = (more) => ({ kind: "picture", id: "p1", text: long.slice(0, 190), said: "", at: new Date(now).toISOString(), kept: true, file: "", there: true, why: "", private: false, url: "", ...more });
const DECIDED = [decidedRow({ kind: "plan", id: "c1", said: long.slice(0, 280) }), decidedRow({ url: "https://box.example/kept-0123456789ab.html" }), decidedRow({ id: "p2", kept: false, why: "changed" })];
const withDecided = () => { const d = overTopics(12); return { ...d, projects: d.projects.map((p) => ({ ...p, topics: p.topics.map((t) => ({ ...t, decided: DECIDED })) })) }; };
const readingPlan = { key: "d0-0/c1", from: 200, text: Array.from({ length: 900 }, () => long.slice(0, 160)).join("\n") };
const decidedPage = (more = {}, herdr = {}) => detail(null, { ...herdr, topics: { data: withDecided(), open: "d0-0", proj: topics.projects[0].project, ...more } });
Object.assign(scenarios, { "decided-list-narrow": doneList({ narrow: true, inside: true }, withDecided()), "decided-page": decidedPage(), "decided-open": decidedPage({ reading: readingPlan }), "decided-open-narrow": decidedPage({ reading: readingPlan }, { narrow: true, inside: true }) });

// Folded by state and unfolded, with 90 topics that wait and long words everywhere
const calm = (list) => list.map((i) => ({ ...i, short: long.slice(0, 90), size: { secs: 700, words: "to try, 12 steps, 12 min" } }));
const calmDay = { ...fullDay, cards: { ...fullDay.cards, items: [...calm(fullDay.cards.items), ...Array.from({ length: 12 }, (_, n) => ({ ...cards.items[0], id: `t:late${n}`, kind: "task", task: `late${n}`, title: long, project: "project:bandroom", due: "2000-01-01", needs: true }))] } };
const longWaits = Array.from({ length: 90 }, (_, n) => ({ ...topics.projects[0].topics[0], id: `w${n}`, name: `w${n}`, title: long, state: "blocked", line: long, cards: [], sessions: [], waiting: { why: n % 4 ? long : "", on: n % 3 === 1 ? long : null, until: n % 3 ? null : "2026-12-28" } }));
const calmTopics = { ...topics, projects: topics.projects.map((p, i) => (i ? p : { ...p, topics: [...p.topics, ...longWaits] })) };
const unfolded = Object.fromEntries(["planned", "blocked", "idea", "done"].map((s) => [`state:${s}:bandroom`, 50]).concat([["tasks:bandroom", 50], ["due:bandroom", 50], ["due", 50], ["rest", 50], ["finished", 50], ["answered", 50], ["off", 50], ["waiting", 50]]));
for (const [name, more] of [["", {}], ["-narrow", { narrow: true, column: true, inside: true }]]) {
  const project = (extra) => ({ word: "topics", data: calmDay, status, topics: { data: calmTopics, proj: "bandroom" }, views: { list: shownViews, on: "" }, ...more, ...extra });
  Object.assign(scenarios, { [`calm-project${name}`]: project({}), [`calm-project-open${name}`]: project({ unfolded }), [`calm-all${name}`]: viewed("", { data: calmDay, topics: { data: calmTopics }, ...more }),
    [`calm-all-open${name}`]: viewed("", { data: calmDay, topics: { data: calmTopics }, unfolded, ...more }), [`calm-two-minutes${name}`]: viewed("Two", { data: calmDay, topics: { data: calmTopics }, ...more }, { list: [{ ...plain, name: "Two", minutes: 30 }] }) });
}

// A project's Decisions page, a long file with every subject open: Herdr stops a draw that takes too long
const decision = (i) => ({ words: `${long.slice(0, 90)} [a link](https://box.example/${i}) and **made-up** words, ${i}.`, src: "Jordy, 12-20, card `made-up`.", was: i % 3 ? "" : long.slice(0, 60), line: `made-up line ${i}` });
const subjects = [{ name: "", n: 0, items: [{ text: long }] }, ...Array.from({ length: 14 }, (_, s) => ({ name: `Subject ${s} ${long.slice(0, 50)}`, n: 15,
  items: [{ smaller: "A smaller heading" }, ...Array.from({ length: 12 }, (_, i) => decision(s * 100 + i)), ...(s % 2 ? [{ head: ["What", "Now", "From spring", "Who"], rows: Array.from({ length: 3 }, () => [long.slice(0, 60), "$1", "$2", "Store"]) }] : [])] }))];
const decisionsGot = (more = {}) => ({ raw: "", got: { project: "bandroom", file: "/v/decisions.md", vault: "v", note: "decisions", total: 200, conflicts: ["decisions.sync-conflict-1.md"], subjects, ...more } });
const someOpen = (n) => Object.fromEntries(subjects.slice(0, n).map((s, i) => [`dec:bandroom:${i}:${s.name}`, true]));
const allOpen = Object.fromEntries(subjects.map((s, i) => [`dec:bandroom:${i}:${s.name}`, true]));
const decisions = (more = {}, got = decisionsGot()) => ({ word: "topics", data: real, status, unfolded: allOpen, ...more, topics: { data: topics, open: "dec:bandroom", proj: "bandroom", inside: true, decided: { "dec:bandroom": got } } });
const askedOn = (more = {}) => { // thirty questions on its lines, with their replies
  const quick = Array.from({ length: 30 }, (_, i) => ({ id: `on${i}`, talk: `on${i}`, on: `made-up line ${100 + i % 12}`, text: long, at: "2026-12-21T11:20:00-06:00", state: i % 5 ? "done" : "none", reply: i % 5 ? long : "", reply_at: i % 5 ? "2026-12-21T11:21:00-06:00" : null, why: "", needs: "" }));
  const d = decisions({ unfolded: someOpen(2), ...more });
  return { ...d, topics: { ...d.topics, data: { ...topics, projects: topics.projects.map((p) => (p.project === "bandroom" ? { ...p, quick } : p)) } } };
};
Object.assign(scenarios, { "decisions-long": decisions(), "decisions-first-open": decisions({ unfolded: {} }), "decisions-column": decisions({ narrow: true, column: true, inside: true }),
  "decisions-asked": askedOn(), "decisions-asked-column": askedOn({ narrow: true, column: true, inside: true }),
  "decisions-empty": decisions({}, decisionsGot({ total: 0, subjects: [], conflicts: [] })), "decisions-unread": decisions({}, { error: away }),
  "view-details-talk": detail(null, { topics: { data: talked, open: "talk:long", proj: "bandroom" } }),
  "view-details-decisions": detail(null, { unfolded: allOpen, topics: { data: topics, open: "dec:bandroom", proj: "bandroom", decided: { "dec:bandroom": decisionsGot() } } }),
  "decisions-button": topicked({ proj: "bandroom", data: { ...topics, lines: topics.lines.map((l) => (l.project === "bandroom" ? { ...l, decisions: true } : l)) } }) });

// The jobs that run by themselves, their list under the word Jobs and one of them beside it, at both widths and in Details
const ran = Math.floor(Date.now() / 1000) - 7200;
const oneJob = (name, group, more = {}) => ({ id: name, name, group, what: `What ${name} is for.`, result: "A card on the phone", link: "", when: "0 8 * * *", last: ran, status: "ok", error: "", ai: false, cost: null, ...more });
const notes = Array.from({ length: 6 }, (_, i) => ({ at: ran - i * 86400 * 7, line: i === 1 ? "" : `Made-up line ${i}: ${long}`, note: `made-up/review-${i}`, failed: i === 2 }));
const reviewed = [oneJob("Monthly review", "review", { id: "monthly-review", before: notes }), oneJob("Weekly check-in", "review", { id: "weekly-checkin", next: ran + 86400, before: notes.slice(0, 1) }),
  oneJob("Speed look", "review", { id: "speed-look", status: "new", last: null })];
const jobsGot = { vault: "made-up", server: { at: ran + 7200, failed: false, list: [...reviewed, oneJob("Morning note", "tell", { status: "off" }), oneJob("Weekly news", "tell", { when: "0 18 * * 0", ai: true, cost: { run: 0.01, month: 0.05 } }),
  oneJob("Sort new mail", "do", { when: "15 7,12,17 * * *", ai: true, status: "failed", error: "the made-up server didn't answer, and these words are long so that they are cut off in the line" }),
  oneJob("Read the statements", "do", { when: "30 10 3 * *", ai: true, link: "https://example.invalid/sheet" }), oneJob("Build the pages", "keep", { when: "*/10 * * * *" })] },
  macs: [{ machine: "mac", at: ran + 7200, list: [oneJob("Nightly check", "mac", { when: "0 3 * * *" }), oneJob("To Hermes and back", "mac", { when: "*/1 * * * *" })] }] };
const jobsAt = (more = {}, unfolded = [], id = "") => ({ word: "jobs", data: real, status, ...more, jobs: { got: jobsGot, unfolded }, topics: { data: topics, ...(id && { open: `jobs:${id}` }) } });
// The foot on a thing that is no topic: a result's card (one box, with Ask beside it), an opened job and an area
const footOn = (kind, id, n) => ({ ...topics, projects: [...topics.projects.filter((p) => p.project), { project: null, topics: [], cards: [], sessions: [], done: 0, quick: Array.from({ length: n }, (_, i) => (
  { id: `on${i}`, talk: `on${i}`, box: true, at: new Date(ran * 1000).toISOString(), text: `Made-up question ${i} ${long}`, state: "done", reply: `Made-up reply ${long}`, reply_at: new Date(ran * 1000).toISOString(), thing: { kind, id, said: "made up" } })) }] });
Object.assign(scenarios, { "foot-result": { ...scenarios["not-right"], topics: { data: footOn("result", "fin", 7) } }, "foot-job": { ...jobsAt(), topics: { data: footOn("job", "Sort new mail", 2), open: "jobs:Sort new mail" } },
  "foot-area": { word: "topics", status, data: withBoard, topics: { data: footOn("area", "home", 2), proj: "area:home" } } });
Object.assign(scenarios, { "jobs": jobsAt(), "jobs-unfolded": jobsAt({}, ["part:keep", "part:mac"]), "jobs-narrow": jobsAt({ narrow: true }), "jobs-rail": jobsAt({ rail: true }),
  "job-open": jobsAt({}, [], "monthly-review"), "job-open-all": jobsAt({}, ["before:monthly-review"], "monthly-review"), "job-open-narrow": jobsAt({ narrow: true }, [], "monthly-review"),
  "job-link": jobsAt({}, [], "Read the statements"), "job-gone": jobsAt({}, [], "nope"), "jobs-main": jobsAt({ main: true, there: { topic: "jobs:speed-look" } }),
  "jobs-away": { ...jobsAt(), jobs: { got: { server: { at: null, failed: true, list: [] }, macs: jobsGot.macs } } }, "jobs-unread": { ...jobsAt(), jobs: { got: null, error: "made up: gi didn't answer" } },
  "view-details-jobs": detail(null, { jobs: { got: jobsGot }, topics: { data: topics, open: "jobs:monthly-review" } }) });
const ownJob = (name, more) => oneJob(name, "mac", { id: `mac-com.example.${name}`, press: [], ...more });
Object.assign(scenarios, { "jobs-own": jobsAt({}, ["part:mac"], "mac-com.example.Weekly summary") });
scenarios["jobs-own"].jobs.got = { server: null, macs: [{ machine: "mac", at: ran - 7200, list: [ownJob("Weekly summary", { when: "weekdays 15:00", press: ["run"] }), ownJob("Gone", { status: "failed", error: "no plist of that name in LaunchAgents", when: "", last: null })] }] };
const pressable = { ...jobsGot, server: { ...jobsGot.server, list: jobsGot.server.list.map((j) => ({ ...j, press: j.status === "off" ? ["resume"] : j.group === "keep" ? [] : ["run", "pause"] })) } };
const pressAt = (more, extra = {}, id = "Weekly news") => ({ ...jobsAt(extra, [], id), jobs: { got: pressable, ...more } });
// "What starts it": off and on, Change, and the picker with more than one time
const day = { kind: "day", hours: [7, 12, 17], minute: 15 };
const timed = { ...jobsGot, server: { ...jobsGot.server, list: jobsGot.server.list.map((j) => (j.id === "Sort new mail" ? { ...j, press: ["run", "pause", "often"], asks: "each run", cost: { run: 0.2, month: 18 }, why: long,
  often: { kinds: ["hour", "day", "days5", "week"], mins: [], now: day, usual: { kind: "hour", minute: 15 }, usual_line: "15 * * * *" } } : j)) } };
const startsAt = (more = {}, extra = {}) => ({ ...jobsAt(extra, [], "Sort new mail"), jobs: { got: timed, ...more } });
const editing = { id: "Sort new mail", was: "15 7,12,17 * * *", draft: { ...day, hours: [7, 9, 12, 17] } };
Object.assign(scenarios, { "job-starts": startsAt(), "job-off-sure": startsAt({ sure: ["Sort new mail", "pause"] }), "job-often": startsAt({ edit: editing }),
  "job-often-narrow": startsAt({ edit: { ...editing, sure: true } }, { narrow: true }) });
Object.assign(scenarios, { "job-buttons": pressAt({}), "job-sure": pressAt({ sure: "Weekly news" }), "job-said": pressAt({ said: { "Morning note": ["Off.", false] } }, {}, "Morning note"),
  "job-buttons-narrow": pressAt({ said: { "Weekly news": ["Not done. Hermes didn't take it.", true] } }, { narrow: true }) });

// Shared jobs: the button, what the places have, one before it is added, an added one and its new version
const reach = [["Reads", "~/.claude/projects (your words are in this)"], ["Writes", "only its own results folder"], ["Internet", "On: any address, and your home network too. This Mac's own ports and socket files are shut"],
  ["Never", "your private notes, keys or the keychain"], ["Your sessions", "Claude's session files hold what was said in them, not only the counts, and it reads all of it"]];
const sharedRow = (more = {}) => ({ name: "counted", place: "team", by: "Sam", costs: "Nothing: no AI", when: "Mon 8:30", on: false, reaches: reach, newer: false, ...more });
const sharedJob = (status, more) => oneJob("Counted", "mac", { id: "mac-com.global-inbox-shared.counted", status, last: status === "new" ? null : ran, when: more?.on ? "Mon 8:30" : "switched off", press: ["run"], shared: sharedRow(more) });
const sharedAt = (id, data = {}, row, more = {}, adds = {}) => ({ ...jobsAt(more, [], id), jobs: { got: { ...jobsGot, shared: true, macs: [{ machine: "mac", at: ran + 7200, list: [...jobsGot.macs[0].list, ...(row ? [row] : [])] }] } }, adds: { data, ...adds } });
const places = { ok: true, places: [{ place: "team", error: "", jobs: [{ id: "team/counted", name: "Counted", what: "Counts the made-up notes of a folder.", by: "Sam", costs: "Nothing: no AI", refused: "" },
  { id: "team/thinker", name: "thinker", what: "", by: "", costs: "", refused: "jobs that use AI can't be added yet" }] }, { place: "far", error: "the made-up repo didn't answer, in words that are long enough to be cut or go on to a second line", jobs: [] }, { place: "empty", error: "", jobs: [] }] };
const program = "import os\n\n# <a href=x>not a link</a> https://example.invalid/never\nfor n in range(3):\n    print(n)\n";
const shownJob = (files = { "job.json": '{\n "name": "Counted"\n}\n', "count.py": program }) => ({ ok: true, id: "team/counted", commit: "a".repeat(40), name: "Counted", what: "Counts the made-up notes of a folder.", result: "A line with the number", by: "Sam",
  run: "count.py", when: "Mon 8:30", costs: "Nothing: no AI", needs: [], changed: "2026-12-28 by Kim", reaches: reach, asks: { FOLDER: { ask: "Folder with the notes", gets: "write" }, TITLE: { ask: "A title", gets: "words" } }, files });
const newerGot = (more) => ({ ok: true, same: false, commit: "b".repeat(40), changed: "2026-12-30 by Sam: “counts weekends too”", files: [{ file: "count.py", lines: [["@", "@ -1,3 +1,3 @@"], [" ", "import os"], ["-", "DAYS = 5"], ["+", "DAYS = 7"]] }],
  more, reaches: reach, asks: more.length ? { FOLDER: { ask: "Folder with the notes", gets: "write" } } : {} });
const newAt = (more, narrow = {}) => sharedAt("mac-com.global-inbox-shared.counted", { "new:counted": newerGot(more) }, sharedJob("ok", { on: true, newer: true }), narrow);
Object.assign(scenarios, { "shared-list": sharedAt("", {}, sharedJob("new")), "shared-list-narrow": sharedAt("", {}, sharedJob("ok", { on: true, newer: true }), { narrow: true }),
  "shared-shelf": sharedAt("+shared", { "+shared": places }), "shared-shelf-narrow": sharedAt("+shared", { "+shared": places }, null, { narrow: true }), "shared-shelf-reading": sharedAt("+shared"),
  "shared-before": sharedAt("+shared/team/counted", { "+shared/team/counted": shownJob() }), "shared-before-narrow": sharedAt("+shared/team/counted", { "+shared/team/counted": shownJob() }, null, { narrow: true }),
  "shared-before-long": sharedAt("+shared/team/counted", { "+shared/team/counted": shownJob(Object.fromEntries([["count.py", `${"x = 1  # made up\n".repeat(11000)}`], ...Array.from({ length: 39 }, (_, i) => [`f${i}.py`, "pass\n"])])) }),
  "shared-before-refused": sharedAt("+shared/team/counted", { "+shared/team/counted": { ok: false, said: "jobs that use AI can't be added yet" } }),
  "shared-added": sharedAt("mac-com.global-inbox-shared.counted", {}, sharedJob("new")), "shared-added-on": sharedAt("mac-com.global-inbox-shared.counted", {}, sharedJob("ok", { on: true }), { narrow: true }),
  "shared-taking": sharedAt("mac-com.global-inbox-shared.counted", {}, sharedJob("new"), {}, { taking: "counted" }),
  "shared-gone": sharedAt("mac-com.global-inbox-shared.counted", {}, null, {}, { gone: { "mac-com.global-inbox-shared.counted": "Taken off. Its program is in the Trash; its results stay." } }),
  "shared-newer": newAt([]), "shared-newer-more": newAt(["Internet goes on: any address, and your home network too"], { narrow: true }),
  "shared-said": sharedAt("mac-com.global-inbox-shared.counted", {}, sharedJob("new"), {}, { said: { "mac-com.global-inbox-shared.counted": ["it changed, look again", true] } }),
  "view-details-shared": detail(null, { jobs: { got: { ...jobsGot, shared: true } }, adds: { data: { "+shared/team/counted": shownJob() } }, topics: { data: topics, open: "jobs:+shared/team/counted" } }) });

// Sharing one of your own: the button, before a copy is made, no words yet, stopped, ready to go, sent
const mineRow = ownJob("Weekly summary", { id: "mac-my.weekly", mine: "my.weekly", when: "weekdays 15:00", press: ["run"] });
const mineGot = (more = {}) => ({ ok: true, id: "my.weekly", name: "Weekly summary", words: true, places: [{ place: "team-jobs", who: "only who was let in" }, { place: "global-inbox", who: "may be public" }], to: "", files: {}, stops: [], shown: "", ...more });
const mineFiles = { "job.json": '{\n "name": "Weekly summary"\n}\n', "summary.py": program };
const mineAt = (got, more = {}, adds = {}) => sharedAt("+share/my.weekly", got ? { "+share/my.weekly": got } : {}, mineRow, more, adds);
const ready = mineGot({ files: mineFiles, to: "team-jobs", at: "github.example/garden-club/team-jobs", as: "sam · 12+sam@users.noreply.example.com", shown: "a".repeat(64) });
Object.assign(scenarios, { "share-button": sharedAt("mac-my.weekly", {}, mineRow), "share-reading": mineAt(null), "share-no-words": mineAt(mineGot({ words: false })), "share-not-made": mineAt(mineGot(), { narrow: true }),
  "share-stopped": mineAt(mineGot({ files: mineFiles, to: "team-jobs", stops: ["summary.py, line 31: “Acme”, a word on your list", "summary.py, line 40: “sam@shop.example”, email, in a line that is long enough to go on to a second one"] })),
  "share-ready": mineAt(ready), "share-ready-narrow": mineAt(ready, { narrow: true }), "share-pick": mineAt(mineGot({ files: mineFiles })), "share-instead": mineAt({ ...ready, instead: true, folder: "weekly-summary" }), "share-away": mineAt({ ...ready, shown: "", away: "git took too long" }),
  "share-sent": mineAt(ready, {}, { said: { "+share/my.weekly": ["Sent to team-jobs as a pull request. Somebody there reads and joins it.", false] } }),
  "share-refused": mineAt({ ok: false, said: "its plist can't be read" }) });

// Questions from the box on top of Messages: on their way, answered with a long reply not opened yet, failed; and one's own page
const boxed = (id, state, more = {}) => ({ id, talk: id, kind: "say", at: new Date(now).toISOString(), box: true, state, project: null, text: long, key: null, task: null, session: null,
  from: { name: "jordy", kind: "person" }, to: { name: "answering run", kind: "agent" }, asked: { card: null, topic: null, talk: id }, read: "2000-01-01T00:00:00Z", came: null, ...more });
const boxSaid = { ...said, mine: { ...said.mine, messages: [boxed("bw", "way"), boxed("bn", "none", { why: long }), ...Array.from({ length: 12 }, (_, i) => boxed(`ba${i}`, "answered",
  { came: { text: `${long}\n\n${long}\n`.repeat(8), at: new Date(now).toISOString() }, needs: long })), ...said.mine.messages] } };
const quickOn = (key) => ({ ...topics, projects: [{ ...topics.projects[0], project: key, topics: [], quick: [writtenThere("ba0", { box: true, reply: long, reply_at: "2026-12-21T11:20:00-06:00" })] }] });
Object.assign(scenarios, { "messages-box": talk({}, { said: boxSaid }), "messages-box-narrow": talk({ narrow: true, column: true }, { said: boxSaid }),
  "box-talk": topicked({ data: quickOn(null), open: "talk:ba0", proj: "" }), "box-talk-project": topicked({ data: quickOn("bandroom"), open: "talk:ba0", proj: "bandroom" }) });

// Bigger cards: the heaviest pages with the switch on, a card being twice a line
const heavy = ["full-all", "full-all-open", "full-project", "full-project-tasks", "calm-all-open", "calm-all-open-narrow", "views-more", "views-double", "views-topics", "views-of-tasks",
  "one-200-finished-60-cards", "one-50-finished-50-projects", "done-200", "search-many", "page-full", "views-late", "column-done-see", "shape-tasks", "shape-double-tasks", "tasks-board"];
// (not "calm-project-open": at the limit as lines, so it has cards for one draw only, which is broken off)
// without these a task is a line: five buttons, as `of` gives a task in sight, and the topics read
const five = { show: [["done", "Done"], ["off", "Put off"], ["snooze", "Later"], ["start", "Start"]].map(([id, label], n) => ({ id, label, main: !n })), more: [{ id: "drop", label: "Drop" }] };
const pressed = (x) => (x.buttons ? x : { ...x, buttons: five });
const asCards = (s) => ({ ...s, cards: true, ...(!s.topics?.data && { topics: { ...s.topics, data: topics } }), ...(s.data && { data: { ...s.data,
  ...(s.data.cards?.items && { cards: { ...s.data.cards, items: s.data.cards.items.map(pressed) } }),
  ...(s.data.board && { board: { ...s.data.board, columns: Object.fromEntries(Object.entries(s.data.board.columns).map(([k, l]) => [k, l.map(pressed)])) } }) } }) });
Object.assign(scenarios, Object.fromEntries(heavy.filter((n) => scenarios[n]).map((n) => [`cards-${n}`, asCards(scenarios[n])])),
  { "cards-shape-edit": { ...scenarios["shape-edit"], cards: true } });

// All live sessions, its switch on: a few, none, and far more than are ever open
const allOf = (n) => Array.from({ length: n }, (_, i) => ({ id: `run${i}`, name: `${i} ${long.slice(0, 90)}`, role: "impl", state: ["waits", "works", "idle"][i % 3], project: "bandroom",
  since: now / 1000 - i * 60, private: !(i % 7), at: [`a${i}`], button: "Go to session", args: ["resume", `run${i}`] }));
const listed = (n, more = {}) => ({ word: "sessions", sessions: true, data: { ...real, live: [{ address: "lone", state: "idle", name: long }, ...allOf(n).map((r) => ({ address: r.at[0], state: r.state, name: "" }))] }, status, topics: { data: { ...topics, running: allOf(n) } }, ...more });
Object.assign(scenarios, { sessions: listed(5), "sessions-narrow": listed(5, { narrow: true, column: true }), "sessions-many": listed(200), "sessions-cards": listed(40, { cards: true }),
  "sessions-none": listed(0, { data: real }), "sessions-loading": listed(0, { topics: {} }), "sessions-unread": listed(0, { topics: { error: away } }) });

// A topic's page with 40 answers, 30 results and 30 talks, all of them new and every fold open: the longest page that must be drawn whole
const fullPage = (n, more = {}) => { // `n`: how many of each, [answers, results, talks]
  const at = (i) => new Date(now - i * 6e4).toISOString(), some = (k, make) => Array.from({ length: k }, (_, i) => make(i));
  const page = { ...topics.projects[0].topics[0].page, since: at(9999), new: n[0] + n[1] + n[2], new_at: at(1), answers: some(n[0], (i) => ({ id: `an${i}`, about: `${i} ${long.slice(0, 120)}`, text: "The warm white, as on the door", at: at(i) })),
    came: some(n[1], (i) => ({ id: `ca${i}`, kind: "report", text: `${i} ${long.slice(0, 160)}`, left: "The hinges", at: at(i), thread: i % 5 ? [] : [{ you: false, text: "A reply to it", at: at(i) }] })),
    talk: some(n[2], (i) => ({ id: `ta${i}`, text: `${i} ${long.slice(0, 100)}`, at: at(i), reply: "The warm white.", reply_at: at(i), state: "replied" })) };
  const all = { ...topics, projects: topics.projects.map((p) => ({ ...p, topics: p.topics.map((t) => (t.name === "paint" ? { ...t, page } : t)) })) };
  return topicked({ data: all, open: "paint", folds: ["answers:paint", "came:paint", "talks:paint"], kept: ["decided", "answers", "came", "about", "sessions", "talks"].map((k) => `paint/${k}`) }, more);
};
Object.assign(scenarios, { "topic-full": fullPage([40, 30, 30]), "topic-full-narrow": fullPage([40, 30, 30], { narrow: true, column: true }), "topic-full-cards": fullPage([40, 30, 30], { cards: true }) ,
  "view-details-topic-full": detail(null, { topics: { ...fullPage([40, 30, 30]).topics, proj: "bandroom" } }) });

// The view of topics and sessions: 115 topics, each fifth with a session, and 20 sessions, half of them on no topic
const workAll = (more = {}, extra = {}) => { // `extra`: what else the view says
  const rows = allOf(20), states = ["needs", "works", "stopped", "planned", "blocked", "idea"];
  const many = { ...topics, running: rows, projects: topics.projects.map((p, i) => ({ ...p, topics: i ? [] : Array.from({ length: 115 }, (_, k) => ({ ...p.topics[0], id: `w${k}`, name: `w${k}`, title: `${k} ${long.slice(0, 120)}`, state: states[k % 6], cards: [],
    sessions: k < 50 && !(k % 5) ? [{ id: rows[k / 5].id, name: rows[k / 5].name, state: rows[k / 5].state }] : [] })) })) };
  return { word: "topics", sessions: false, data: { ...real, live: rows.map((r) => ({ address: r.at[0], state: r.state, name: "" })) }, status, topics: { data: many }, views: { list: [{ ...plain, name: "Work", what: "work", group: "work", ...extra }], on: "Work" }, ...more };
};
Object.assign(scenarios, { work: workAll(), "work-narrow": workAll({ narrow: true, inside: true }), "work-column": workAll({ narrow: true, column: true, inside: true }),
  "work-unfolded": workAll({ unfolded: { "queue:Planned": 50, "queue:Waiting": 50, "queue:No plan yet": 50 } }), "work-cards": workAll({ cards: true }), "work-area": workAll({}, { area: "home" }) });

// Pick a project once, its switch on: each list under a pick, the drop-down open, narrow, and the Settings screen
const pick = (s, more = {}) => ({ ...s, pickOne: true, topics: { data: topics, ...s.topics, proj: "bandroom" }, ...more });
Object.assign(scenarios, { "pick-none": { ...scenarios["full-all"], pickOne: true }, "pick-project": pick(scenarios["full-project-tasks"]),
  "pick-open": pick(scenarios["full-project-tasks"], { choosingPick: true }), "pick-narrow": pick(scenarios["full-project-tasks"], { narrow: true, column: true }),
  "pick-sessions": pick(listed(40)), "pick-sessions-cards": pick(listed(40, { cards: true })), "pick-messages": pick(scenarios["messages-asked"]),
  "pick-mail": pick({ ...scenarios["full-all"], word: "mail" }), "pick-shape-edit": { ...scenarios["shape-edit"], pickOne: true } });
// The Settings screen with everything on it, and at its longest: 40 views and buttons, and every release note opened
const choosing = [{ value: false, label: "Off", on: true }, { value: true, label: "On", on: false }];
const everySetting = { file: "~/.config/gi/settings.json", groups: Array.from({ length: 6 }, (_, g) => ({ name: `Made-up group ${g + 1}`, rows: Array.from({ length: 6 }, (_, i) => ({
  name: g || i ? `made_up_${g}_${i}` : "local_page", what: "What this made-up setting is for, said at length so that it goes on to a second line in a narrow tab.", now: i % 2 ? "/a/made-up/folder/with/a/name/that/has/no/place/to/break/".repeat(3) : "off",
  note: i ? "" : "Opens a port on this Mac, for this Mac only.", shown: null, choices: i ? [] : choosing, add: i % 2 || !i ? "" : `"made_up_${g}_${i}": {"a-name": {"file": "a-made-up-file.md"}}` })) })) };
const computer = (many, own = {}) => ({ version: "61", server: true, all: everySetting, sources: ["orchard", "a source with a long made-up name, longer than a narrow tab"], news: Array.from({ length: many }, (_, i) => ({ title: `A made-up change, number ${i + 1}`, lines: Array.from({ length: 4 }, () => "What it does, said in a line that is long enough to go on to a second one in a narrow tab.") })),
  tones: { soul: false, own: false, ready: ["plain", "warm", "dry", "short"].map((name) => ({ name, on: name === "dry", sounds: ["A made-up line of how it talks.", "And another, as long as they come."] })), ...own } });
const settings = (s, more = {}) => ({ ...s, computer: computer(8), ...more });
Object.assign(scenarios, { settings: settings(scenarios["shape-edit"]), "settings-narrow": settings(scenarios["shape-edit-narrow"]), "settings-reading": scenarios["shape-edit"], "settings-soul": settings(scenarios["shape-edit"], { computer: computer(1, { soul: true }) }),
  "settings-longest": settings(scenarios["shape-edit"], { computer: computer(200), notes: 200 }) });
// "New since your update" on top of it: a choice, a changed default and a line to add by hand, with long words, and a refusal
const brought = [
  { name: "local_page", what: "Open in your browser: Overview as a web page that only this Mac can open, made up at length to go on to a second line.", head: "new", was: null, now: "off", note: "Opens a port on this Mac, for this Mac only.", add: "", choices: [{ value: false, label: "Off", on: true }, { value: true, label: "On", on: false }] },
  { name: "unusual_weeks", what: "How many weeks a made-up count looks back.", head: "changed", was: "6", now: "8", note: "", choices: [], add: 'To set it, put "unusual_weeks": 6 in ~/.config/gi/a-very-long-made-up-folder/of-settings/that-has-no-place-to-break/settings.json' }];
Object.assign(scenarios, { "settings-new": settings(scenarios["shape-edit"], { computer: computer(8, {}), settingSaid: ["local_page", "Not done: `local_page` changed since it was shown. Look again."] }) });
scenarios["settings-new"].computer.settings = brought;
scenarios["settings-new-narrow"] = { ...scenarios["settings-new"], ...scenarios["settings-narrow"], computer: scenarios["settings-new"].computer };
// Buttons at the left: alone, and with Sessions, the pick and the bigger cards all on
const railed = (s, more = {}) => ({ ...s, rail: true, ...more });
const all3 = (s, more = {}) => railed(pick(s), { sessions: true, cards: true, ...more });
Object.assign(scenarios, { rail: railed(scenarios["full-all"]), "rail-narrow": railed(scenarios["full-all"], { narrow: true, column: true }), "rail-tasks": railed({ ...scenarios["full-all"], word: "tasks" }),
  "rail-messages": railed(scenarios["messages-asked"]), "rail-mail": railed({ ...scenarios["full-all"], word: "mail" }), "rail-sessions": railed(listed(40)), "rail-sessions-many": railed(listed(200)),
  "rail-all": all3(scenarios["full-project-tasks"]), "rail-all-narrow": all3(scenarios["full-project-tasks"], { narrow: true, column: true }), "rail-all-sessions": all3(listed(40)),
  "rail-all-messages": all3(scenarios["messages-asked"]), "rail-shape-edit": railed(scenarios["shape-edit"]) });
// Views as buttons: 38 of them with long names, topics and sessions among them, each with its number; the box that moves them; under a pick
const ownViews = [...manyViews, { ...plain, name: "Work", what: "work", group: "work" }], strip = { row: ["topics", "sessions", ...ownViews.map((v) => v.name)], own: true };
const owned = (more = {}, views = {}) => railed(viewed("Everything", more, { list: ownViews, strip, ...views }));
Object.assign(scenarios, { "rail-own": owned(), "rail-own-narrow": owned({ narrow: true, column: true }), "rail-own-edit": owned({}, { shaping: { box: "edit" } }), "rail-own-pick": pick(owned()),
  "settings-own-longest": owned({ computer: computer(200), notes: 200 }, { shaping: { box: "edit" } }), "settings-own-narrow": owned({ narrow: true, column: true, computer: computer(8) }, { shaping: { box: "edit" } }),
  "rail-own-work": railed(workAll({}), { sessions: true, views: { list: ownViews, on: "Work", strip } }) });

// Cards one after another: the second of forty in a row of three hundred, with the first one's Undo; and the end, with all of them skipped
const many300 = Array.from({ length: 300 }, (_, n) => card(n)), ids300 = many300.map((c) => `c:${c.id}`);
const inRow = (cur, more = {}) => ({ data: { ...real, board, cards: { ...cards, items: many300.slice(0, 40) } }, pick: cur === "end" ? null : cur,
  row: { from: { at: "all" }, ids: ids300, cur, done: { [ids300[0]]: "answered" }, skipped: cur === "end" ? ids300.slice(1) : [], sent: [[ids300[0], { what: "answer", words: long, name: long }]] }, ...more });
Object.assign(scenarios, { "row-wide": viewed("", inRow(ids300[1])), "row-narrow": viewed("", inRow(ids300[1], { narrow: true, column: true })), "row-rail": railed(viewed("", inRow(ids300[1]))),
  "row-end": viewed("", inRow("end")), "row-end-narrow": viewed("", inRow("end", { narrow: true, column: true })),
  "view-details-row": detail(ids300[1], inRow(ids300[1])), "view-details-row-end": detail(null, inRow("end")) });

// The walk-through of a first install: each page, in a wide column and a narrow one
const computerRows = { version: "1", server: false, sources: [], news: [], settings: [], tones: { soul: false, own: false, ready: [] },
  all: { file: "made-up.json", groups: [{ name: "Folders", rows: ["vault", "repos_folder"].map((name) => ({ name, what: "Made up: a folder.", now: "a-very-long-made-up-folder/that-has-no-place-to-break/at-all", note: "", shown: null, choices: [], add: `"${name}": "FOLDER"` })) }] } };
for (let page = 1; page <= 7; page++) for (const [end, more] of [["", {}], ["-narrow", { narrow: true, column: true }]]) {
  scenarios[`walk-${page}${end}`] = { alone: true, word: "topics", rail: true, data: real, status: idle, views: { list: [], on: "" }, walk: { page }, computer: computerRows, ...more };
}

// The line about a newer version, in each of its states
for (const n of Object.keys(NEWS)) Object.assign(scenarios, { [`news-${n}`]: newsShown(n), [`news-${n}-narrow`]: newsShown(n, { column: true, narrow: true }) });

let failed = 0;
const check = async ([name, state]) => {
  if (name.startsWith("view-details-")) {
    const dir = mkdtempSync(`${tmpdir()}/view-details-`);
    return drawn(name, dir, drawDetails(dir, state));
  }
  const dir = mkdtempSync(`${tmpdir()}/needs-me-`);
  cpSync(`${here}screens/task-list`, `${dir}/task-list`, { recursive: true });
  for (const link of ["mail-lib.js", "lib-plan.js", "lib-view.js"]) { // links here, real files once installed
    rmSync(`${dir}/task-list/${link}`);
    copyFileSync(`${here}screens/task-list/${link}`, `${dir}/task-list/${link}`);
  }
  writeFileSync(`${dir}/task-list/preview.js`, `export default ${JSON.stringify(state)};\n`);
  await drawn(name, dir, `${dir}/task-list`);
};
const drawn = async (name, dir, mod) => {
  const [ok, out] = await new Promise((done) => execFile("herdr-app", ["check", mod], { timeout: 60000 }, (e, stdout, stderr) => done([!e, stdout + stderr])));
  if (!ok) failed++;
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${ok ? "" : `\n${out}`}`);
  rmSync(dir, { recursive: true, force: true });
};
const only = process.argv.slice(2); // names to draw; none = all
const waiting = Object.entries(scenarios).filter(([name]) => !only.length || only.includes(name));
await Promise.all(Array.from({ length: 3 }, async () => { while (waiting.length) await check(waiting.shift()); })); // three at a time: Herdr stops a draw that takes too long, and a crowd makes them slow
process.exit(failed ? 1 : 0);
