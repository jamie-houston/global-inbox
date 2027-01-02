// The made-up world of the pictures in docs/pictures: three projects, their topics, cards, tasks, mail and messages, for the Mac's Overview and
// the phone's page alike. Nothing here is anybody's. Used by pictures.mjs only.
import { execFileSync } from "node:child_process";

import { filled, filledAlone } from "./fill.mjs";

const code = new URL("..", import.meta.url).pathname;
const python = (words, data) => JSON.parse(execFileSync("python3", ["-c", `import json, sys\nsys.path.insert(0, sys.argv[1])\nd = json.load(sys.stdin)\n${words}`, code], { input: JSON.stringify(data) }));
export const ago = (min) => new Date(Date.now() - min * 60000).toISOString();
const day = (n) => new Date(Date.now() + n * 86400000).toLocaleDateString("sv-SE");
const HOUR = 60;

// --- the plan ------------------------------------------------------------------
export const PLAN = `Dark colors for the recipe pages, so they are easy to read in the evening.

## Parts

### Chunk 1: the colors
Two sets of colors in one file. Nothing on the pages changes yet.

### Chunk 2: the switch
A button at the top right. It keeps what you picked.

## Choices

### What should it start with?
- What the phone or computer uses (recommended)
- Always light
`;

// --- topics --------------------------------------------------------------------
const steps = (done, ...names) => names.map((name, n) => ({ id: `s${n}`, n, name, done: n < done }));
const goes = (id) => ({ button: "Go to session", args: ["resume", id] });
const sitting = (id, name, state, step, more = goes(id)) => ({ id, name, role: "impl", state, step, ...more });
const topic = (id, title, state, about, more = {}) => ({ id, name: id, kind: "topic", title, about, description: about, state, line: "", since: null, private: false, for: null, made: [], steps: [], place: 1,
  cards: [], sessions: [], came: [], said: [], notes: [], left: [], tasks: [], answered: false, ...more,
  page: { next: "", waits: "", since: ago(30), new: 0, new_at: null, asked: [], answers: [], came: [], talk: [], older_answers: 0, older_came: 0, older_talk: 0, ...more.page } });
const over = (min, text, see) => { const at = Date.now() / 1000 - min * 60; return { ended: at, signed: 0, came_out: { text, see, at } }; }; // one that is done
const SEARCH = "Should the search look in your own notes too?", PRINT = "Print one recipe and look at it.";
const searchBox = topic("search-box", "Search box", "needs", "Find a recipe by what is in it", { line: SEARCH, steps: steps(2, "Plan", "Find by name", "Find by ingredient"),
  cards: [{ id: "q:recipe-site:notes", kind: "question", text: SEARCH, needs: true, waits_for_reply: false }], sessions: [sitting("s-search", "Search box", "idle", 2)],
  page: { next: "Find by ingredient", waits: "your answer", new: 1, new_at: ago(12),
    answers: [{ id: "a1", about: "Search while you type, or after Enter?", text: "While I type", at: ago(5 * HOUR) }],
    came: [{ id: "r1", kind: "report", text: "Finding a recipe by its name works. Try it with “soup”.", left: "find by ingredient", at: ago(12) }],
    talk: [{ id: "t1", text: "Does it find plurals too?", at: ago(3 * HOUR), state: "done", why: "", reply: "Yes: “tomato” also finds “tomatoes”.", reply_at: ago(3 * HOUR - 1), needs: "" }] } });
const topicsOf = {
  "recipe-site": [searchBox,
    topic("dark-colors", "Dark colors", "needs", "Easy to read in the evening", { line: "Plan waits for your yes", steps: steps(0, "Plan", "The colors", "The switch"),
      cards: [{ id: "q:recipe-site:dark", kind: "plan", text: "The plan for Dark colors is ready", needs: true, waits_for_reply: false }], page: { next: "Plan", waits: "your yes to its plan" } }),
    topic("shopping-list", "Shopping list", "works", "What to buy for the picked recipes", { line: "Add up the amounts", steps: steps(2, "Plan", "Pick recipes", "Add up the amounts"),
      sessions: [sitting("s-list", "Shopping list", "works", 2)], page: { next: "Add up the amounts" } }),
    topic("print-view", "Print view", "planned", "One recipe on one page", { line: "The page", steps: steps(1, "Plan", "The page"), page: { next: "The page" } }),
    topic("photos", "Photos", "done", "A photo with each recipe", { line: "Every recipe has its photo.", steps: steps(2, "Plan", "Add them"), ...over(26 * HOUR, "Every recipe has its photo", "Open any recipe") })],
  "garden-shed": [topic("shelves", "Shelves", "planned", "Where the pots go", { line: "Measure the wall", steps: steps(1, "Plan", "Measure the wall"), page: { next: "Measure the wall" } }),
    topic("roof", "Roof", "blocked", "It leaks at the back", { line: "Waits for a dry week", waiting: { why: "Waits for a dry week", on: null, until: null } }),
    topic("lamp", "Lamp", "done", "Light at the bench", { line: "The lamp hangs over the bench.", steps: steps(2, "Plan", "Hang it"), ...over(50 * HOUR, "The lamp hangs over the bench", "Pull its cord") }),
    topic("hooks", "Hooks", "done", "A place for the tools", { line: "Each tool has its hook.", steps: steps(2, "Plan", "Put them up"), ...over(74 * HOUR, "Each tool has its hook", "Look behind the door") })],
  "photo-book": [topic("cover", "Cover", "needs", "The front of the book", { line: "Which photo goes on the cover?", cards: [{ id: "q:photo-book:cover", kind: "question", text: "Which photo goes on the cover?", needs: true, waits_for_reply: false }],
    page: { next: "No plan yet", waits: "your answer" } }), topic("order", "Order of the pages", "idea", "By month or by place", { line: "No plan yet", page: { next: "No plan yet" } })],
};
const NAMES = { "recipe-site": "Recipe site", "garden-shed": "Garden shed", "photo-book": "Photo book" };

// --- cards ---------------------------------------------------------------------
const card = (project, key, kind, ask, text, more = {}) => ({ id: `q:${project}:${key}`, kind, project: `project:${project}`, group: "needs", needs: true, title: NAMES[project], text, key: `${project}:${key}`, ask,
  choices: [], actions: ["answer", "talk", "snooze", "go"], thread: [], private: false, at: ago(12), ...more });
const cardItems = [
  card("recipe-site", "notes", "question", "choose", SEARCH, { choices: ["Yes, everywhere", "Only in the recipes"], recommended: 0 }),
  card("recipe-site", "dark", "plan", "plan", "The plan for Dark colors is ready", { record: "r1", asked_by: "11111111-2222-3333-4444-555555555555", file: "dark-colors", at: ago(40),
    summary: ["Dark colors for the evening, with a switch.", "Two chunks, about an evening each."], actions: ["approve", "change", "discuss", "snooze", "go"] }),
  card("recipe-site", "print", "question", "todo", PRINT, { at: ago(90) }),
  card("photo-book", "cover", "question", "choose", "Which photo goes on the cover?", { choices: ["The lake", "The long table"], at: ago(3 * HOUR) }),
];
const cards = { front_desk: { id: "front-desk", kind: "front-desk", name: "Front desk", needs: 4, unfiled: 0, snoozed: 0, chips: {} },
  projects: Object.entries(NAMES).map(([label, name]) => ({ id: `project:${label}`, name, area: label === "recipe-site" ? "work" : label === "photo-book" ? "family" : "home", label, needs: 0, snoozed: 0, chips: {}, last_line: "", group: "touched", sessions: [] })),
  items: cardItems, groups: { blocked: [], running: [], touched: [], history: [] }, snoozed: [], tasks_as_of: null };

// --- tasks and mail: only with the server ----------------------------------------
const task = (id, state, title, more = {}) => ({ id, source: "todoist", title, context: null, minutes: null, priority: 4, due: null, target: null, deadline: null, pinned: false, important: false, step: false, status: "active",
  area: "home", note: null, project: null, topics: [], description: "", fields: {}, recurring: false, folder: null, n: 1, actions: ["start", "alone"], state, ...more });
const TASKS = [
  task("b1", "todo", "Order the shed's window", { context: "computer", minutes: 10, due: day(0), project: "garden-shed", priority: 1 }),
  task("b2", "todo", "Take the library books back", { context: "errands", minutes: 30, due: day(1), area: "family", priority: 2 }),
  task("b3", "doing", "Write the soup recipes down", { context: "computer", minutes: 60, area: "work", project: "recipe-site", priority: 2 }),
  task("b4", "todo", "Ask the neighbours about the hedge", { context: "phone", minutes: 10 }),
  task("b5", "todo", "Pick ten photos of the summer", { context: "computer", minutes: 30, area: "family", project: "photo-book" }),
  task("b6", "waiting", "The paint for the door comes", { project: "garden-shed" }),
  task("b7", "backlog", "Build a bench from the old boards", { context: "home", minutes: 60 }),
  task("b8", "todo", "Oil the garden gate", { context: "home", minutes: 10 }),
];
export const board = { columns: Object.fromEntries(["backlog", "todo", "doing", "waiting", "done"].map((s) => [s, TASKS.filter((t) => t.state === s)])),
  facets: { areas: ["home", "work", "family"], projects: Object.entries(NAMES).map(([value, label]) => ({ value, label })), topics: [], contexts: ["home", "errands", "phone", "computer"] }, questions_total: 0, in_main: [] };

const email = (id, group, level, rec, type, title, sender, summary, why, more = {}) => ({ id, group, level, rec, type, title, detail: "", link: `https://mail.google.com/mail/u/0/#all/${id}`, added: ago(60), sent: ago(90),
  summary, why, addr: `${id}@example.com`, sender, unsub: { kind: "none", done: false }, ...more });
const EMAILS = [
  email("window", "followup", "now", "task", "delivery", "Your window: pick a day", "The glass shop", "They can bring the window on two days and ask which one.", "They hold both days until tomorrow."),
  email("school", "followup", "know", "read", "other", "The summer party", "School", "The party moves to the hall if it rains.", "Good to know, nothing to do."),
  email("sale", "archived", "routine", "archive", "promo", "Everything for the garden, 20% off", "Garden shop", "A sale.", "You never open these.", { unsub: { kind: "oneclick", done: false } }),
  email("sale2", "archived", "routine", "archive", "promo", "Last days of the sale", "Garden shop", "The same sale.", "You never open these."),
  email("receipt", "archived", "routine", "archive", "receipt", "Thank you for your order", "Paper shop", "A receipt for paper.", "A receipt, kept."),
  email("old", "delete", "routine", "trash", "other", "Your code", "Photo service", "A sign-in code that is no longer good.", "It is used up."),
];
export const mail = { groups: ["followup", "delete", "archived", "dated"].map((group) => ({ group, items: EMAILS.filter((e) => e.group === group).map(({ group: _, ...e }) => e) })) };

// --- messages --------------------------------------------------------------------
const me = { name: "robin", kind: "person" }, session = { name: "session", kind: "agent" }, desk = { name: "front desk", kind: "agent" };
const chat = (n, title) => ({ id: `${n}1111111-2222-3333-4444-555555555555`, title, alive: true });
const msg = (id, min, more) => ({ id, at: ago(min), kind: "answer", from: me, to: session, text: "", about: "", key: null, task: null, project: "recipe-site", state: "", says: "", over: false, session: null, came: null, ...more });
const finished = [msg("f1", 12, { kind: "report", from: session, to: desk, text: "Finding a recipe by its name works. Try it with “soup”.", result: "Finding a recipe by its name works", left: "find by ingredient", session: chat("a", "Search box") }),
  msg("f2", 5 * HOUR, { kind: "report", from: session, to: desk, project: "garden-shed", text: "The wall is measured: two shelves fit.", result: "Two shelves fit on the wall", left: "nothing", session: chat("b", "Shelves") })];
const said = { mine: { me: "robin", messages: [
  msg("m1", 4, { kind: "discuss", text: "Can it also look in the titles only?", key: "recipe-site:print", state: "arrived", says: "The session has it and is still open. No answer yet.", session: chat("c", "Print view") }),
  msg("m2", 5 * HOUR, { text: "While I type", about: "Search while you type, or after Enter?", key: "recipe-site:type", state: "answered", says: "The session answered.", session: chat("a", "Search box"), came: { text: "It searches with each letter now.", at: ago(5 * HOUR - 9) } }),
  msg("m3", 26 * HOUR, { text: "Two, if they fit", about: "How many shelves?", key: "garden-shed:shelves", project: "garden-shed", state: "answered", says: "The session answered.", session: chat("b", "Shelves"), came: { text: "Two shelves fit.", at: ago(5 * HOUR) } }),
], finished }, agents: [], failed: {} };

// --- the Mac's states --------------------------------------------------------------
const status = { queue: null, mix: null, task: null, agent: null, model: null, since: null, ends: {}, last: [], lines: [], agents: [{ name: "claude", model: "sonnet", room: null, open_only: false }], hub: null, split: null, unsent: 0, ticks: [] };
const glanceOf = (tasks, fill = filled) => {
  const due = tasks.length ? [{ task: "b1", id: "t:b1" }] : [];
  const projects = Object.entries(topicsOf).map(([project, topics]) => ({ project, queue: project === "recipe-site", topics, cards: [], sessions: [], quick: [], done: topics.filter((t) => t.state === "done").length,
    state: topics[0].state, first: topics[0].title }));
  projects[0].quick = [{ id: "k1", text: "How many recipes are there?", at: ago(50), state: "done", why: "", reply: "Forty, of which six are soups.", reply_at: ago(49), needs: "" }];
  const given = { projects, tasks: tasks.map((t) => ({ id: t.id, under: t.project, area: t.area })), needs: [...cardItems.map((c) => ({ project: c.project.slice(8), id: c.id })), ...due], notes: Object.keys(NAMES) };
  const lines = python(`from core import one_view, topics\nprint(json.dumps({"stands": topics.STANDS, "open": topics.OPEN, "lines": one_view.lines(d["projects"], d["tasks"], d["needs"], set(d["notes"]), set(d["notes"]))}))`, given);
  return fill({ ...lines, tasks_as_of: null, projects, loose: [], answers: [], off: {} })[0];
};
const dueCard = { id: "t:b1", kind: "task", project: "project:garden-shed", group: "needs", needs: true, title: "Order the shed's window", text: null, due: day(0), task: "b1", actions: ["done", "discuss", "snooze", "start", "alone"] };
const sized = (list) => python(`from core import cards\nprint(json.dumps([{**i, **({"short": cards.gist(i["text"]), "size": cards.size(i, d["plan"])} if i["kind"] in ("question", "plan") else {})} for i in d["list"]]))`, { list, plan: PLAN });
const withButtons = (list, fill = filled) => fill({ ...cards, items: sized(list) })[0], quietly = (fill) => ({ questions: [], queue: [], cards: withButtons(cardItems, fill), said: { ...said, mine: fill(said.mine)[0] }, failed: {} }), quiet = quietly(filled);
/** Overview as anybody has it (`alone`), and with the server's tasks and mail. */
export const mac = {
  alone: (more = {}, top = {}) => ({ alone: true, views: { list: views.list, on: "" }, word: "topics", data: quietly(filledAlone), status, plans: { r1: { plan: PLAN, before: null } }, topics: { data: glanceOf([], filledAlone), ...top }, ...more }),
  full: (more = {}, top = {}) => ({ word: "topics", data: { ...quiet, cards: withButtons([...cardItems, dueCard]), board: filled(board)[0] }, status, plans: { r1: { plan: PLAN, before: null } }, topics: { data: glanceOf(TASKS), ...top },
    mail: { data: mail, at: Date.now(), fresh: true, archivedToday: 6 }, ...more }),
};

// --- questions from the box on top of Messages: on its way, answered and not opened, failed ---
const BOXED = [["q1", 0, "Which paint did we pick for the shed?", { state: "way" }], ["q2", 6, "How many cups are in a liter?", { state: "answered", reply: "A little over 4 (4.2 US cups).\n\nI know this one; I didn't look it up." }],
  ["q3", 14, "Is there a recipe with lentils?", { state: "none", why: "It took longer than 2 minutes." }]];
const UNREAD = "1970-01-01T00:00:01+00:00";
/** Overview in a narrow place, on Messages. */
export const macBox = () => {
  const state = mac.full({ word: "messages", column: true }), rows = BOXED.map(([id, min, text, { reply, ...x }]) => msg(id, min, { kind: "say", to: { name: "answering run", kind: "agent" }, project: null, text, talk: id, box: true, read: UNREAD,
    asked: { card: null, topic: null, talk: id }, ...x, ...(reply && { came: { text: reply, at: ago(min - 1) } }) }));
  const { said } = state.data;
  return { ...state, data: { ...state.data, said: { ...said, mine: { ...said.mine, messages: [...rows, ...said.mine.messages] } } } };
};

// --- the two tries, and the views ------------------------------------------------------
export const view = (name, more) => ({ name, what: "", project: "", area: "", status: "", step: "", due: "", place: "", minutes: 0, show: "", group: "project", order: "", agent: null, filters: [], ...more });
/** What a lookup found, on its card: `size` characters, with an address as long as shops make them, a word with no space and what a page could forge. */
const KETTLES = ["# Kettles that are quiet", "**Model A** is the one to take, says [the shop](https://shop.example/a) and <b>so do others</b>.", "", "    Model A    $229    1.7 liters", "    Model B    $189    1.5 liters", "",
  `The page: https://shop.example/kitchen/kettles/model-a-brushed-steel/${"0123456789abcdef".repeat(8)}?color=steel&size=1.7.`, "W".repeat(70), "Plain: http://plain.example/a"].join("\n");
export const LOOKUP = (size) => ({ result: size ? `${Array.from({ length: 300 }, (_, i) => `${i + 1}. A made-up line about kettles, as long as one on a page.`).reduce((all, l) => (all.length + l.length > size - 60 ? all : `${all}\n${l}`), KETTLES)}\nThe very last line: https://last.example/end` : "Model A costs the least.",
  left: ["Pick a color", "Buy it at https://shop.example/kitchen/kettles/model-a-brushed-steel"], sites: ["shop.example", "kettles.example", "last.example", "tests.example"] });
export const lookupShown = (size, open, more = {}) => {
  const state = mac.alone({ pick: "q:look", found: open ? ["q:look\nread", "q:look\nsites"] : [], ...more });
  const q = { number: 9, id: "look", kind: "finished", task: "t77", thread: "look", project: "", title: "Which kettle is quiet and costs under $250?", text: "Best fit: Model A. https://summary.example/a", choices: ["close"], from: { name: "claude", kind: "agent" }, to: { name: "me", kind: "person" },
    asked: ago(9), stops: null, buttons: buttonsOfCard, short: "Which kettle is quiet?", size: "close", ...LOOKUP(size) };
  return { ...state, data: { ...state.data, questions: [q] } };
};
const buttonsOfCard = { show: [{ id: "answer", label: "Close it", value: "close" }], more: [], say: "" };
/** Bigger cards with words that try them: long ones with no space, wide letters, a long answer on a button. `width`: the window's. */
export const cardsTried = (width, page = {}) => { // `page`: what is picked among the topics, as {proj}
  const narrow = width < 700, state = mac.full({ cards: true, narrow, views: { list: views.list, on: "" } }, { inside: narrow, ...page });
  const WIDE = "WWWWMMMMWWWWMMMMWWWWMMMM";
  return [["Which photo goes on the cover?", `Is ${WIDE} right?`], ["The lake", `${WIDE}${WIDE}`], ["Photo book", `Coverofthephotobook ${WIDE}${WIDE.slice(0, 16)} mmm`],
    ["The plan for Dark colours is ready", `The plan for ${WIDE}${WIDE}${WIDE} is ready to be read through`], ["Shopping list", `Shoppinglist${WIDE}${WIDE} and more WWW`],
    ["Print view", `Print ${WIDE}${WIDE}${WIDE}`], ["Order the shed's window", `Order the ${WIDE}${WIDE}${WIDE} for the shed`]]
    .reduce((all, [was, long]) => JSON.parse(JSON.stringify(all).replaceAll(JSON.stringify(was).slice(1, -1), long)), state);
};
/** "Sessions", its switch on: those of the topics, one on no topic, a private one, and one Herdr alone knows. `long`: names that don't fit. */
export const sessionsShown = (long = "") => {
  const state = mac.alone({ word: "sessions", sessions: true }), since = (min) => Date.now() / 1000 - min * 60;
  const run = (id, name, how, project, min, at, more = {}) => ({ id, name: name + long, role: "impl", state: how, project, since: since(min), private: false, at: [at], ...goes(id), ...more });
  state.topics.data.running = [run("s-search", "Search box", "idle", "recipe-site", 190, "t1"), run("s-list", "Shopping list", "works", "recipe-site", 25, "t2"),
    run("s-tidy", "Tidy the photos", "works", "photo-book", 70, "t3"), run("s-own", "a private session", "idle", "", 40, "t4", { private: true })];
  state.data = { ...state.data, live: [["t1", "idle"], ["t2", "waits"], ["t3", "works"], ["t4", "idle"], ["t5", "idle"]].map(([address, how]) => ({ address, state: how, name: `Seed list${long}` })) };
  return state;
};
export const views = { list: [view("Waiting on me", { status: "needs" }), view("Due today", { due: "today" }), view("Plans to approve", { status: "needs", step: "plan" })], on: "Plans to approve" };
/** Buttons at the left with views of the person's own among them. `more`: further views, each with a button. */
export const ownShown = (more = []) => {
  const state = sessionsShown(), list = [view("Work", { what: "work", group: "work" }), view("Waiting on me", { status: "needs" }), view("Due today", { due: "today" }), ...more];
  const row = ["topics", "Work", "Waiting on me", "sessions", "tasks", "messages", "mail", ...more.map((v) => v.name)];
  return { ...state, word: "topics", rail: true, views: { list, on: "Waiting on me", strip: { row, own: true } } };
};
/** "Work": the topics with their sessions, and those on no topic. `long` as in `sessionsShown`. */
export const workShown = (long = "") => {
  const state = sessionsShown(long), [search, , , own] = state.topics.data.running;
  state.topics.data.projects.flatMap((p) => p.topics).find((t) => t.name === "search-box").sessions = [search];
  state.data.live = state.data.live.map((t) => (t.address === own.at[0] ? { ...t, state: "waits" } : t));
  return { ...state, word: "topics", sessions: false, views: { list: [view("Work", { what: "work", group: "work" })], on: "Work" } };
};
/** The topics that are done, in one list. */
export const overOnes = { list: views.list, on: "", draft: view("", { what: "topic", status: "done" }) };
/** "Filter" open over the table of tasks, with a place picked and not kept yet. */
export const picking = { list: views.list, on: "", draft: view("", { what: "task", place: "computer" }), shaping: { box: "filter" } };
// --- the phone's -------------------------------------------------------------------
const forPhone = (kind, list) => python(`from core import buttons\nprint(json.dumps([{"buttons": buttons.for_phone(buttons.of(d["kind"], x)), **({"do": buttons.pressable(x)} if d["kind"] == "topic" else {})} for x in d["list"]]))`, { kind, list });
const phoneCard = (c, id) => ({ id, rec: true, private: false, machine: "mac", at: c.at, until: 0, kind: c.kind === "plan" ? "plan" : c.ask === "todo" ? "todo" : "choose", title: null, text: c.text, choices: c.choices,
  recommended: c.recommended ?? null, summary: c.summary ?? [], project: NAMES[c.project.slice(8)], plan: c.kind === "plan", thread: [] });
const cardButtons = forPhone("card", cardItems), withSize = sized(cardItems), phoneCards = cardItems.map((c, n) => ({ ...phoneCard(c, `k${n + 1}`), ...cardButtons[n], short: withSize[n].short, size: withSize[n].size }));
const idOf = Object.fromEntries(cardItems.map((c, n) => [c.id, `k${n + 1}`]));
const phoneTopic = (t) => ({ ...t, cards: t.cards.map((c) => idOf[c.id]), sessions: t.sessions.map(({ name, state, step, role }) => ({ name, state, step, role })) });
const phoneTopics = (project, topics) => { const all = glanceOf([]).projects.find((p) => p.project === project).topics, got = forPhone("topic", all.map((t) => ({ ...t, project, asks: { needs: t.cards[0]?.kind }[t.state] }))); return topics.map((t, n) => ({ ...phoneTopic(t), ...got[n] })); };
const OPEN = python(`from core import topics\nprint(json.dumps(topics.OPEN))`, null);
const phoneProjects = Object.entries(topicsOf).map(([label, topics]) => ({ project: NAMES[label], queue: label === "recipe-site", open: OPEN, done: topics.filter((t) => t.state === "done").length, state: topics[0].state, first: topics[0].title,
  sessions: [], cards: [], topics: phoneTopics(label, topics) }));
const phoneBoard = { at: Date.now() / 1000, failed: false, reading: false, today: day(0), notes: Object.fromEntries(Object.values(NAMES).map((n) => [n, true])), link: "https://app.todoist.com/app/task/", words: "Open in Todoist",
  list: TASKS.map((t) => ({ id: t.id, title: t.title, under: NAMES[t.project] ?? null, area: t.area, context: t.context, minutes: t.minutes, priority: t.priority, due: t.due, deadline: t.deadline, step: false, recurring: false, asleep: null, state: t.state })) };
const phoneViews = python(`import core.views as views\nprint(json.dumps([*views.first([]), views.changed({**views.PLAIN, **views.MORE, "name": "By phone"}, ["what=task", "place=phone"])]))`, null);
export const phone = {
  waiting: () => ({ cards: phoneCards, machines: [{ name: "mac", at: new Date().toISOString(), saved: 0 }], projects: phoneProjects, pressed: [], views: phoneViews, views_failed: null,
    fin: [{ id: "f1", at: ago(12), kind: "report", private: false, project: "Recipe site", title: "Finding a recipe by its name works", text: finished[0].text, left: finished[0].left }],
    msgs: [{ id: "s1", at: ago(5 * HOUR), kind: "answer", private: false, project: "Recipe site", text: "While I type", came: { text: "It searches with each letter now.", at: ago(5 * HOUR - 9) }, card: "old", about: "Search while you type, or after Enter?" }],
    boxes: Object.values(NAMES).map((project, n) => ({ id: `bx${n}`, project, pressed: [], ...forPhone("project", [{}])[0], quick: n ? [] : [{ text: "How many recipes are there?", at: ago(50), state: "done", why: "", reply: "Forty, of which six are soups.", reply_at: ago(49), needs: "" }] })),
    ...python(`from core import feed\nprint(json.dumps(feed.first_level(d["projects"], d["cards"], board=d["board"])))`, { projects: phoneProjects, cards: phoneCards, board: phoneBoard }) }),
  plans: { k2: PLAN },
  sent: { agent: "Helper", sent: [
    { id: "w1", words: "Buy lamp oil", at: Date.now() / 1000 - 3000, state: "done", reply: "On your list: Home, due tomorrow", link: null },
    { id: "w2", words: "When does the library close?", at: Date.now() / 1000 - 9000, state: "answered", reply: "At six, and at one on Saturday.", link: null }] },
};
/** The phone's list with the same questions; `asleep`: the Mac is shut, and one more waits for it. */
export const phoneBox = (asleep) => {
  const list = phone.waiting(), rows = BOXED.map(([id, min, text, { reply, state, ...x }]) => ({ id, at: ago(min), kind: "discuss", private: false, project: null, text, came: reply ?? null, card: null, about: null, talk: id, box: true, read: UNREAD,
    asked: { card: null, topic: null, talk: id }, state: reply ? "done" : state, reply: reply ?? "", needs: "", ...(reply && { reply_at: ago(min - 1) }), ...x }));
  return { ...list, msgs: [...rows, ...list.msgs], ask: { id: "box", quick: rows.map(({ talk, ...x }) => ({ ...x, of: talk })), pressed: asleep ? [{ id: "p1", do: "box", text: "When does the library close?", at: ago(2), state: "waiting", why: null }] : [] },
    ...(asleep && { machines: [{ name: "mac", at: ago(40), saved: 0 }] }) };
};

// --- the line about a newer version, in each of its states (adapters/news_mac.py's words) ---
const NEW = [["Update now is a button", "Nothing to paste into Terminal any more."], ["A way back", "To the version before, with one press."], ["Jobs of your own", "They are in the list too."]].map(([title, line]) => ({ title, lines: [line] }));
const FOLDER = "~/overview", TWO = [`git -C ${FOLDER} merge --ff-only 2f6c1ab90d3e`, `${FOLDER}/install.sh`];
const LOCKED = ["Something was cut off and left the folder locked, so it can't go on yet.", "1. Close what else may be using git in this folder, such as a code editor.", "2. Press Copy the command, paste it into Terminal and press Return.", "3. Press Finish."];
const line = (state, head, said, more = {}) => ({ id: "version", state, head, said, notes: [], commands: [], off: false, act: [], ...more });
const FIRST = "Update now is a button, and 2 more", FINISH = [["finish", "Finish"]], SAID = ["The installer said:", "Stopped, nothing changed. Missing:", "  - Claude Code (step 2 of README.md)"];
export const NEWS = {
  new: line("new", "A new version of Overview: 3 things new", FIRST, { notes: NEW, commands: TWO, off: true, act: [["update-2f6c1ab90d3e", "Update now"]] }),
  open: null, // the same, with What's new pressed
  busy: line("busy", "Updating…", "Overview draws itself again in a moment. Open sessions go on."),
  installing: line("not installed", "Updated, but not installed", "It was cut off halfway.", { act: FINISH }),
  halfway: line("halfway", "The update was cut off halfway", "Some files are the new ones, some not yet.", { act: FINISH }),
  locked: line("halfway", "The update was cut off halfway", "Some files are the new ones, some not yet.", { act: FINISH, copy: true, commands: [`rm ${FOLDER}/.git/index.lock`], more: LOCKED }),
  failed: line("failed", "Not updated. You have the version you had", FIRST, { notes: NEW, off: true, act: [["update-2f6c1ab90d3e", "Try again"]], more: SAID }),
  stayed: line("failed", "Not gone back. You have the version you had", "The version before is not in use.", { act: [["go-back", "Try again"], ["ok", "OK"]], more: SAID }),
  broken: line("broken", "It didn't work, and putting it back failed too", "Paste these two commands into Terminal.", { act: [["ok", "OK"]], copy: true, commands: TWO, more: SAID }),
  done: line("done", "Updated: 3 things new", "Update now is a button", { notes: NEW, act: [["ok", "OK"], ["go-back", "Go back to the version before"]] }),
  settings: { ...line("settings", "2 new settings", "A page in this Mac's own browsers, to answer from, and 1 more", { act: [["choose", "Choose"], ["later", "Put off"]] }), id: "mac-settings-new" },
  "done-settings": line("done", "Updated. 2 new settings", "Update now is a button", { notes: NEW, act: [["choose", "Choose"], ["ok", "OK"], ["go-back", "Go back to the version before"]] }),
};
/** "New since your update" on the Settings screen, in the words of core/settings_list.py: two to choose, a line to add, a changed default; `said`: a press that was refused. */
const BROUGHT = [
  { name: "local_page", what: "A page in this Mac's own browsers, to answer from.", head: "new", was: null, now: "off", note: "Opens a port on this Mac, for this Mac only.", add: "",
    choices: [{ value: false, label: "Off", on: true }, { value: true, label: "On", on: false }] },
  { name: "tasks", what: "Overview's task list on a Mac without a server.", head: "new", was: null, now: "off", add: "",
    note: "Changes where your tasks are kept: a file on this Mac, which your sessions are shown too. It needs the source “local” in the same file first.",
    choices: [{ value: null, label: "Off", on: true }, { value: "local", label: "On this Mac", on: false }] },
  { name: "project_folders", what: "The folders of your notes in which projects are looked for.", head: "new", was: null, now: "areas and resources", note: "", choices: [],
    add: 'To set it, put "project_folders": ["projects"] in ~/.config/gi/settings.json' },
  { name: "machine", what: "What this computer is called in the record.", head: "changed", was: "here", now: "this Mac", note: "", choices: [], add: 'To set it, put "machine": "..." in ~/.config/gi/settings.json' },
];
export const settingsShown = (said, more = {}) => mac.alone({ views: { list: [], on: "", shaping: { box: "edit" } }, settingSaid: said,
  computer: { version: "61", server: false, sources: [], news: [{ title: "Update Overview with a press", lines: ["The line that tells you about a newer version has Update now."] }], tones: { soul: false, own: false, ready: [] }, settings: BROUGHT }, ...more });
/** A page of a first install's walk-through. */
export const walkShown = (page) => mac.alone({ walk: { page }, rail: true, computer: { version: "1", server: false, sources: [], news: [], settings: [], tones: { soul: false, own: false, ready: [] } } });
export const newsShown = (name, more = {}) => mac.alone({ jobs: { got: { server: null, macs: [], news: NEWS[name === "open" ? "new" : name] } }, newsOpen: name === "open", ...more });
