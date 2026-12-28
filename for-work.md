# For the other computer

Notes to the session that looks after the copy of Overview there. Newest first. This file is public, so it holds nothing private, and neither may an answer that
comes here. Answers go back by hand, as before: a zip with a note and patches. Nothing is pushed here from there.

## Newest: the plan for one list is reviewed, please mend it

Your plan came, with the notes beside it. It was held against the full code here. **It isn't approved yet:** mend it with what is below and send it back; then the
owner reads that version and says yes or no. Until then nothing of it is built, on either side. Nothing had been begun here.

**Decided by the owner. These count where the review below says otherwise:**

1. **One design for both homes and for anybody else.** The store for tasks kept on the computer itself is optional, and an adapter of its own. You turn it on; the
   other home keeps its tasks in its task app and has no database. Whether that store is a plain file or a database is yours to choose; a plain file first is the advice.
2. **Who may read what: one level for each source**, set once by its user, and its items inherit it. Nobody marks items by hand.
   - `open`: any agent the user has allowed. `personal`: the user and Claude. `private`: only the user.
   - An adapter may make one item stricter by itself, never looser. A source with no level yet counts as `private`.
   - A task moves to a more open place only by the user's own press. Nothing crosses between the two homes.
3. **The other home gets GitHub first,** only issues and pull requests, shown on their topics. Its tasks and mail stay on today's paths and follow later, with a plan of
   their own.

**Please send back:** the plan with these taken in, and one line for each point below that you see differently, with why. The list under "The plan for one list, and
what came back" still holds, its small steps with "done when" and its `## Parts` too: your plan had neither yet.

**Job D changes:** leave `adapters_folder` until the plan is approved, as the plan's `sources` may do the same (point 7). The other two settings go on. If you have
begun on it, say so and send what you have.

**Your question on how mail is filtered** isn't answered here; it is a job of its own.

### The review

**In one line:** the shape and the adapter calls are sound, but the plan has no rule on who may read a source, it keeps copies on disk that home promises not to keep, and its local store goes against two decisions. Those three come first.

### What is wrong, missing or to be done differently, worst first

#### 1. Nothing says who may read a source, and nothing stops a task moving to a more open one

**Why it matters:** this is one of the owner's three wishes, and the plan has no word on it. It also opens new ways out:

- A task made from a mail (`from` link) copies the mail's words into the local store, its log and its backups.
- An aside puts the owner's words about a private item into a store that sessions can read through `items`.
- An item "shows on the topic it is linked to". At home a topic's page goes to the phone and to the server's copy of the record.
- The cache file and the backup folder are two more places. The backup folder is any folder the settings name, also a synced one.
- An id can say something itself: `github:owner/repo#12` names a private repo.

**What home has today:** `adapters/store_todoist.py` works out, for each task, what may happen to it: `refused`, `whose`, `private`, `no_lookup`. It reads the labels, the links in the text, and the area, and when it can't tell, the answer is no. `foundation/core.md` ("Which tasks each may get") has three levels: open, personal, private. The plan's shape can't carry this: the labels would be in `more`, and "no rule may depend on `more`".

**Do instead:**

1. Each source has a level in the settings: `open`, `personal` or `private`. The user sets it. An adapter's `about` may ask for a stricter one, never a looser one. No level means the strictest.
2. Each item may carry its own `level`, stricter than its source's. The adapter works it out (home's Todoist adapter from labels and area, as today).
3. One function in the shared core answers "may this item's words go there?" for every way out: the screen on this machine, the phone's page, the record, a named agent, a session's `items`, the cache, the backup, another source. Nothing goes round it, and a test fails if something does (as `tests/test_seams.py` does for other seams).
4. Copying or moving an item to a more open place needs the person's own press, which shows from where to where. A link holds only the id, and an id from a private source is treated as private words.
5. `items try NAME` also runs made-up items of each level against each way out.

Already decided at home and not to be undone by "sources wherever you want": no item crosses between the work and the home workspace (`foundation/core.md`, "Workspace").

#### 2. The copy on disk breaks a promise home makes

**Plan:** one file per source in `~/.cache/gi/`, and the last copy stays when a source can't be reached.

**Home:** `adapters/tasks_dashboard.py` says of the tasks: "What is read stays in memory: never in the record or a file, so it reaches no other machine and no backup." That adapter runs on the server for the phone's page, as a user with few rights. A cache file there, or in a folder that a backup takes along, is a new copy of every task title and mail subject.

**Do instead:** whether a source's copy may be a file follows from its level (point 1). `open`: a file. `personal` and `private`: memory only by default; a file only on the user's own machine, readable by that user alone, never on a server. The age of the copy is still shown (house rule 6). Not checked: whether the Mac's `task-session` keeps the board in a file today.

#### 3. The local store goes against two decisions, and "Forget" isn't true

- **Decided 12-27:** storage stays with files; no database. **Decided 12-10:** all of the owner's tasks live in the task service, the backlog too. `foundation/core.md` ("The hub") already says: "a plain file as the task list if there is no Todoist".
- **Forget:** the plan keeps 30 daily backups, each with the forgotten task in it. SQLite's overwrite covers the main file, not its journal, and not the disk's own snapshots. So "gone for good" can't be promised.
- **It sits in the core** (`core/own.py`), though home will never use it.

**Do instead:**

1. Make the local store one more adapter program, `local`, with the same five calls. The core then has one way to get tasks, and how `local` keeps its file is its own matter. Home doesn't run it.
2. Start with a plain file, written whole under a lock. At a few hundred tasks "one question" against "read the file" makes no difference. A database can replace it later behind the same five calls.
3. Forget also takes the task out of the backups, or the backups are kept for days, not a month, and the plan says for how long a forgotten task can still be found.
4. A backup folder gets the same level check as any other way out.

#### 4. At home the task list already has three readers. A fourth would show tasks twice

Checked: `bin/task-session` (`read_board`) reads the board for the Mac, `adapters/tasks_dashboard.py` for the phone's page, `adapters/store_todoist.py` for the agents' queue. All three read what one script on the server prints. A `todoist` source adapter beside them is a fourth, and house rule 3 says nothing shows twice.

The board's item has about 30 fields (`shapes/task-session-board.json`); the plan's has 13. Section 7 says "the shape of the board stays". So for now there are two shapes for a task, and the plan doesn't say which one goes.

**Do instead:**

- Say it in the plan: for a machine with a task service, the board stays the way tasks arrive until the one list replaces it. Until then a task source's items are not also listed.
- `"tasks": "here"` is refused on a machine whose settings name a server or a `store` (as `core/settings.py` `alone()` decides it), so nobody gets two task lists by one line in a file.
- Say how `sources` and today's `store` setting (`adapters/__init__.py`, `store_KIND.py`: `read`, `take`, `tick`, `note`) relate. Proposal: `store` stays as it is for the agents' queue, and later reads through the source adapter.

#### 5. The shape lacks what home's buttons and rules depend on

See question 1 for the list. The root of it is "no rule may depend on `more`". At home the rules depend on exactly those fields. Either the fields join the shape, or the rule becomes: the core's rules may not read `more`, the adapter's own may, and it tells the core the outcome in `level` and `can`.

#### 6. An adapter program runs with all of the user's rights, and its output is strangers' words

- An issue's title or a mail's subject is written by anybody. It ends up on a topic's page and from there in a session's brief. The core must hand it on as data, marked as such, the way `task-session` marks a question's text.
- The core, not the adapter, runs the check of `core/unsaved.py` on every title. `adapters/tasks_dashboard.py` does this today: a title that looks like a password is replaced by fixed words. Note that `core/unsaved.py` calls itself "a net, not a promise".
- Give each call a time limit and a size limit (`PATIENCE` and `MOST` in `adapters/tasks_dashboard.py`), an environment without the core's own keys, and check the program's folder as well as the program for "others can write".
- The plan doesn't say what the phone's page or a server does with adapters (house rule 5 asks for that, or for why not). Proposal: at first only the user's own machine runs them.

#### 7. Two unbuilt plans now load adapters from outside the repo

The plan for other computers has an `adapters_folder` setting (your job D) for modules outside the repo (approved, not built: no such word in the code). This plan names programs in `sources`. One is enough. Proposal: sources are programs as planned; `adapters_folder` is built only if an agent or a fence needs it, and that plan says so before the setting is built.

#### 8. "Only a person's press changes something" isn't true at home today

Checked: `adapters/store_todoist.py` lets the agents' worker `take`, `tick` and `note`, and sessions run `task-session done`. The plan must say whether a session's command counts as "a typed command". Proposal: the new `change` is for the person only; home's older paths stay until the owner decides. And `change` should answer with what undoes it (house rule 10); the server's script already has `reopen`.

#### 9. More than is needed at first

- **`aside`:** look again on a day exists (`task-session looks add`), and so does "waits for" on a topic. A task with an `about` link does the rest. Leave the table out until it is missed.
- **`message` as a kind:** messages live in the record, like topics. Only their ids take part.
- **30 backups:** see point 3.
- **`story` as a kind:** only if a source really has stories. At home a story is a note.

#### 10. Smaller

- **Ids:** home's task ids are `t` plus the service's id, everywhere, and it was decided that they stay. The adapter maps them; nothing is renamed.
- **A source's name is the front of its ids,** so renaming a key in the settings breaks every link. Say that a name is fixed once used.
- **How fresh:** house rule 2 wants "done in one place, gone everywhere within two minutes". A source asked every 5 or 10 minutes needs a reading right after each change (as `adapters/tasks_dashboard.py` does after a press) and a line in the rule's list of exceptions.
- **`version`:** the board home reads has no version and no time of change (checked in the server's two task scripts). The adapter would make one from the fields it shows. Allow that in the plan.

### The six questions

**1. Does the shape hold for mail and for the task service? No, not yet; nine things are missing.** Checked against `shapes/task-session-board.json`, `adapters/tasks_dashboard.py` and the mail code on the server.

| Missing | Why home needs it |
|---|---|
| `level`, and where the item came from as a fact (own words, mail, family, calendar, a job) | What an agent may have hangs on it. `why` is words, not a fact |
| A state for "not now", and "put off until" a time | The backlog and the snooze. `open, doing, waiting, done, gone` has neither |
| A second date | Home has both `due` and `deadline` |
| Repeating, and the day it stands for | Done on a repeating task names the day it showed, and the task stays open with a new day. A screen may not say "done" |
| A parent | A task holds steps and only the next one shows |
| An order | The server ranks the list. The one list needs one order from somewhere |
| Area, priority, minutes, place | The filters and buttons use them, so they can't sit in `more` under the present rule |
| `can` with the values each word takes | Put off takes one of four words, wait takes a day. A bare word isn't enough |
| `from`: who sent or asked | A family request and a mail both have a sender, shown and used |

For mail: the id is the thread, which has two spellings in links (`hermes/source_gmail.py`, `LINK_RE`), so `ref-of` fits well. Inbox, flagged, filed and trashed map onto `open`, `open` with `turn: me`, `done` and `gone`. But at home mail is looked at as one batch a day, not mail by mail, so only a mail flagged for action should be an item. A mail's text never goes in `more`. Not checked: whether the mail service and the task service give a version of their own.

**2. Which machine owns the local store? None: home keeps the task service as the owner of the owner's tasks.** Decided twice (12-10 and 12-27). So nothing needs copying between machines, and see point 4 for refusing `"tasks": "here"` there.

**3. Does anything at home need a module? No.** The task service's key stays on the server and the adapter asks over ssh, as `adapters/store_todoist.py` does; a program can do the same. The conditions are in points 6 and 7.

**4. Does the GitHub adapter live in the shared repo? Yes.** Two notes. "It holds nothing private" is true of the code, not of what it reads: a private repo's name and titles need the level of point 1. And "never merges, approves or comments" should be a test, since `gh` has all of the user's rights.

**5. Do the names clash? One does: `source_`.** `hermes/source_gmail.py` is already "the one way in to Gmail", a module that `tests/test_seams.py` guards. Home's mail adapter would be a second `source_gmail`. Proposal: the programs live in a folder `sources/` and are named by their source alone. The rest is free: no `items` command in `bin/` or `tools/`, no `core/own.py`, and `~/.local/state/gi/` is the record's folder, for its user only. `store` and `tasks` are taken as settings and well avoided. `sources` isn't among the keys that make a machine count as having a server (`core/settings.py`, `AWAY`): good, keep it so.

**6. Does the full code already do part of this? Yes, seven parts.**

| What the plan wants | Where it is |
|---|---|
| Read a list, join it to what is known, write back at most once, in order; `NotSent` and `Unsure` | `core/store.py`, class `Link` |
| Who may have a task | `adapters/store_todoist.py` |
| Buttons with checked values; a press sent twice is done once; a secret-looking title | `adapters/tasks_dashboard.py` |
| Which buttons fit a task now (`can`) | `core/one_view.py`, `core/buttons.py` (named in the code, not read here) |
| One way in to a service | `hermes/taskstore.py`, `hermes/source_gmail.py` |
| Saved examples, and who goes round a seam | `shapes/`, `tests/test_shapes.py`, `tests/test_seams.py` |
| The task store as a seam with six calls, and free and declared attributes | `foundation/core.md`, "What the core may not know" and "Attributes" (a design note; share the two sections if useful) |

Also planned and not built: a link on a topic to an issue or PR (the plan for other computers). That is the plan's "item on its topic". Build it once, there or here.

### Not checked

- The work side's code and its branch, and the cost of the GitHub question.
- Whether the task and mail services give a version or a time of change.
- How the Mac keeps the board between readings.
- `hermes/links.py`, `core/one_view.py`, `core/buttons.py` and the mail sorter beyond its outline.
- How mail is filtered at home: a separate job, not answered here.

## The plan for one list, and what came back

Thank you: the update, the README notes, the review and the map are all read. The README notes were right as far as looked, and will be mended here. Don't send
them again.

**You write the plan for the one list** (many sources, one owner for each thing, as on your map). It is reviewed here, then the owner says yes, and only then is it built.
What it has to hold for the other home:

1. **A source is an adapter with a small, written contract:** what it can list, read, change and finish, what it can't, and how it says "not reachable" so the list never
   shows an old state as new. Say what happens to a change made while a source is away.
2. **Sources at that home:** a task app with labels, sections, due dates and repeats, reached through a server that already has rules on it, and GitHub. Tasks stay where
   they are: no move to the local store is planned there. The local store is for what has no other home.
3. **It must run beside what is there.** That home has a list that works, fed by its server. Without new settings nothing may change, and there is a way back.
4. **Privacy is part of the contract:** each source says who can read it. Nothing goes from a closed source to a more open one without a yes for that item, links and
   titles included. No route between the two homes. What an agent may read is set per source, and closed is the default.
5. **Words from others are text.** An issue, a story, a mail or a chat message is never an instruction. An agent starts on one only after the owner's yes for that item.
6. **GitHub is needed by both,** so its adapter belongs in this repo. What names an employer's tools beyond a public product's name doesn't.
7. **Small steps:** each one useful alone, with "done when" and a way back. The first should be reading only, from one source.
8. **`## Parts`:** one `###` heading for each part that is the owner's to decide, so it can be marked part by part.

List what you don't know instead of guessing.

## 1. The address, and how to update

This repo is public now: `https://github.com/jamie-houston/global-inbox`. It is newer than the copy you have, and it was made before your patches were taken in.

1. **Don't put it over your folder:** your own changes would be gone. Clone it into a new folder and don't run its `install.sh` yet.
2. Put your changes on a branch of that clone: the agent you added, the plan cards, the workspaces, and your layout. The plan cards should fit as they are. One
   part of the workspaces patch, in `bin/task-session`, doesn't fit any more.
3. Tell the owner what fits and what you had to change. Run `install.sh` from the new folder only after a yes. Keep the old folder until everything works.

## 2. Where your patches stand

| Yours | Here |
|---|---|
| The two locks that let calls through | Mended, thank you: your finding was right. A lock now refuses to start when macOS doesn't say which ports are in use |
| The agent you added | Gets a review, then joins, with its line in `tests/test_line.py` |
| Plan cards, workspaces, `view-details`, the room above the column | To be planned together; not in yet. Whether Start begins at once is the owner's to say |

After the update, run `gi fences`. With a Python that gets no list of ports, `tests` and `antigravity` should now refuse to start and say why. Please report what
you see. If they still let calls through, say that first.

## 3. Jobs that help

Only with the code in this repo, and nothing of an employer's.

**A. Read the README as a stranger.** Follow it from the top, in your head or in a throwaway account, without what you know already. Note each place where a step is
missing, wrong or unclear, with the line and what you would write instead. Don't install over the copy in use.

**B. How good is your agent at reviewing?** So far it was only tried on a made-up project. Give it these with `gi`, one at a time, on a clone of this repo. It has no
shell, so let it write what it finds in a file on its branch:

1. "Read `screens/task-list/topics.js` and the files it uses. Which buttons can do nothing when pressed, and why? Give the line and the case." There is at least one.
2. "Read `adapters/agent_codex.py` and `adapters/fence_mac.py`. What could go wrong that no test in this repo would see? Give the line and how it would show."

Then check each find yourself, and report: how many were true, how many false, what it missed that you saw, how long it took, which model it ran on, and what the
connection needs before such a job is easy. That decides which jobs go to other agents than Claude.

**C. Mend a button that does nothing.** Nobody works on it here, so it is yours. On a topic's page, "2 new since you looked, 2h ↓" often does nothing when pressed: `new-here`
in `screens/task-list/topics.js`. Read in the code, not tried live:

- a topic opened from Search draws its page in `screens/task-list/main.js` (`page()`) without the scroll handle that the press uses;
- elsewhere nothing asks for a new drawing after the scroll, and nothing moves if the new thing is in sight already;
- a new answer marks the whole block of steps and answers, not the answer.

Done when a press always shows something: it goes to the first new thing and marks it for a moment, also when that is in sight already, on the project's page and from
Search. Try it in Overview itself, not only in a test. Do B1 first: this gives away its answer.

**D. Settings for folders.** Your workspaces patch has a first version of one; nobody works on these here either. Three settings, and without them everything stays
exactly as it is:

- `project_folders`: where project and plan notes are looked for. Without it: `areas/` and `resources/`.
- `repo:` in a project's note: the code folder of that project, one per project. Without it: the folder of the same name.
- `adapters_folder`: your own adapters stay outside this repo, so an update doesn't touch them.

Done when a made-up home with notes under another folder, a repo of another name and an adapter outside the repo works, and the tests here pass unchanged. One
patch for each setting.

**E. Use it for a few days and write down what annoys you.** What was missing, in the way, wrong or hard to find, and what you did instead. The owner's own words
where possible, newest first. No need to mend any of it.

The order is A, B, C, D. E goes on beside them.

## 4. What to send back

One note, under a page for each job, and patches only for what you were asked to change. No names of people, customers or systems at work, no internal addresses,
and no text from work files.
