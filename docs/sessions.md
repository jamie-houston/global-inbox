# task-session: tasks for Claude sessions

`task-session` hands a Todoist task to a Claude session on this Mac, pauses it and resumes it. `task-session --help` lists
every command. The Todoist key stays on Hermes, so reads and writes go over ssh, all through `hermes()`.
With no server in the settings ([which that is](screens.md)) `hermes()` gives an empty board and calls nobody; a command about a task says "no task
list on this Mac". A folder that isn't named (`vault`, `repos_folder`) is then the home folder.

**On such a Mac there is no front desk either** unless the settings name one (below) (`ALONE` in `task-session`): an answer, a plan's too, and feedback go to the session
that asked; feedback on a finished result goes to the session that made it. If that one is closed, feedback reopens it, and an answer waits until `resume` (Reopen session) hands it over. A report is `over` at once: it stands
on its topic's page. What is the desk's own (`review`, `main`, `handover`, `release`) says there is none, "When there is room" is off, and
`launch` leaves a session its person's own skills, memory and tools. What a session has to know there is the skill in `share/skills/overview/`, which
isn't installed here. `tests/test_sessions_alone.mjs` runs all of it from a copy that holds only what `share/list.txt` names.

**With `front_desk` in its settings such a Mac has one** (`HAS_DESK`). Then a reply that takes work, a talk sent with "Send to the front desk", a dated look that is due and what a script has
to say are typed into the session labelled `role=boss`; with none open, or one at a dialog, messages wait under `reports`, and looks for the next minute. The desk says in the talk what it does with it (`told`). Answers, reports
and the desk's other commands go as without one. Its own program sets the label. `tests/test_desk_alone.py` holds this.

**The front desk that comes with Overview** is switched on by `front_desk` (`desk`; a name of one's own counts as on): on from the start in a first
install, and by a press in Settings otherwise. On starts nothing. The **Front desk** button runs `task-session front-desk`, which goes to an open one or
opens `bin/shared-desk`: Claude on Sonnet with `share/desk-brief.md` and the person's personality, compacted at 200,000 tokens, refused the notes'
`private/` by a guard of its own (also where `private` isn't set), and no Start, as no session has it. Reopened from Overview it is held to the same, and only the
person opens it. It saves an answer to a card only in words the person typed to it last. Nothing else of theirs changes, so Claude asks before
its commands as it does in their other sessions. Switched off, nothing more is typed to one that is open; it is theirs to close.

- **The session app** is one file, `tools/sessions.py` (`app` in the code): the only one that runs `hc` and Herdr and reads what Claude keeps of its sessions. It lists, finds, opens, shows,
  labels, types into and closes a session and reads what was said in it. What a session is *for* (its task, topic, card) stays in `task-session`, as do the
  locks around typing. Two messages to a session name an `hc` command; those words are there too. `launch` starts Claude or Devin and isn't part of it.
- **Which AI** a new session runs is `session_agent` in the settings: `claude`, the value without it, or `devin`. A session that is reopened keeps its own. The front desk, a
  task's session, `unattended` and the runs that only read are always Claude's. Devin gets only the first message: model and permissions are what the person set in Devin, and it
  asks before a command until they allow it there. What is read of its sessions is in `tools/sessions_devin.py`. A Devin session is never written down as guarded, and `launch --private` refuses Devin.
- **State** is in `~/.local/state/task-session/`. `projects-cache.json` there is safe to delete.
- **Starting a session** goes through `launch KIND` (`skills/project/bin/launch`), the one list of model, effort and cache
  time per kind of session.
- **A task's session:** `open` gives a task a session of its own; without `--brief` that session begins by asking the owner
  one question. `start` hands the task to the front desk instead. `board` and `cards` give each open task its `buttons`
  ([the table](screens.md)); `actions` (`session_actions`) says the same of the session alone, for the older panels.
  A question's card on such a task carries the task and only ever `go`.
- **In progress** ([below](#a-task-in-progress-and-who-has-it)).
- **Questions:** `ask WHERE TEXT` records one for the owner, on a project (label, note name or folder) or a task, and notes which session
  asked; `-` as the text takes several lines from stdin. While `cards.back` is there (an `undo` is running), it refuses. It is a card in [`gi`'s record](agents.md#what-was-said) on this Mac: no note or
  task has its words. `answers PROJECT` prints a project's open cards and the answers nobody has taken; `took KEY…` says one is dealt with;
  of two with one name `answers` shows the ids, which work as keys.
  A session's question on a project, and what it takes, go by [the decisions](#decisions).
  Cards aren't written by hand. What stands under `## FOR NAME` (your name in capitals) in an inbox note, or as `Question:` on a task, is taken into the record by the next
  command and out of there, once the note was left alone for a minute; the front desk is told. A task that closes takes its open cards along.
  With `--for NAME` it is a question for [the person outside](ask.md#asking-and-answers), and nothing goes before the owner's Send.
  The first answer counts. A yes to a plan whose note changed since (its session log aside) isn't saved, and the card comes up again;
  with the note gone it isn't saved either, and `ask --plan` refuses a note that isn't there. An answer found in an old copy of a note, on a card that was closed meanwhile, counts for nothing: a report has its words.
  `questions`, `answer`, `later`, `talk` and `reply` are what the panels run. `plan KEY` prints an open plan's text: what the card kept, else its
  note (a card that names a private note keeps none, and a session is refused that one). `unattended` runs a task without waiting for the owner.
- **Who hears an answer** is decided in `core/answers.py`, the first that fits: a plan's goes to nobody by itself; a task's goes to the task's session (with
  the front desk's, it waits for Go to session); else it is typed into the session that asked, if that one is open in Herdr. Everything else waits for the
  front desk: its own cards, those of a desk that was replaced, of a session that is closed or stopped at a dialog. Nothing is typed into the desk. Its Stop
  hook tells it once, when a turn ends, so an idle desk hears it only after its next turn. It reads them with `answers` (no project) and says `took KEY…`.
  The same hook names, once, an answer pressed in Overview or on the phone that another session has (`answers --passed`), as the desk may have asked it too.
  An answer is `held` in the record in one write with its card's end, and `sent` only after telling. Cut off in between, it is told again: to a task's
  session by `continue`, to one that asked with its next answer, and until then the desk has it. If one that asked about a project got it and ended
  without a word, it waits for the desk again.
- **Changing a task:** `set ID WHAT VALUE` takes known values only and writes through `todoist-ops.py`. `agent` is set only by
  the owner. Labels that say where a task came from, or its state, are refused as topics, because they decide what an agent may have.
- **Projects:** `projects` lists active and warm projects, last worked on first. A task with no project note has no row. A session goes to one with
  `file SESSION PROJECT` (`none` takes it back). A session already open is never opened twice.
- **Bring it back:** `bring-back ID` puts a task that waits, is in the backlog or is put off on the list again; its date stays. Of a step, the task it is a step of comes back
  (`todoist-ops.py back`, which the phone's button runs too).
- **Family requests:** `request ID do-it|not-now|done|cant`.
- **Which project a task is in** is said once, by `what-now.py board`: `under`, a label or null. A project note's label wins, an
  active or warm one's first; else the first other label by name that doesn't say where the task came from or its state, the labels set as last (`last_labels`) after them.
  `cards` and the screens go by it, and by the labels themselves with an older Hermes. A label with no note shows in words ("Credit cards").
- **The lines of Projects' left side** are `lines` in `projects-at-a-glance --json` (`core/one_view.py`): each project with its name, where
  it stands, how many cards need you and open tasks it has, then what has no project, by area. A project stands under Needs you while a card
  of it does; else where its most pressing topic that isn't done stands (`rest`); else under "Only tasks"; else under "Nothing open" or Done.
  Every active or warm project note has a line: with no topic, task or card it says "Nothing open", and "1 put off" at the right if
  its only card is put off. A someday or done note has a line only if it has something. The screen counts its cards
  again from the list it shows, so that a filter, a task just closed and `gi`'s own questions keep the lines and the number the same.
- **A task's snooze** is kept on Hermes (`todoist-ops.py snooze ID UNTIL|none`, `snooze.json`; the board gives `asleep`, ms). In this Mac's
  `state.json` it is only if Hermes didn't take it, or the old Tasks panel sent it: the task sleeps if either says so, so one Hermes has isn't kept twice. With Hermes away it holds on the Mac and says so, and
  "Bring it back" says if Hermes may still have it. `/now` and the ranking don't look at it.

## Two presses at once

- `state.json` is changed only under `lock` in the state folder. Nothing holds it while `hc send` waits (up to 200 s), so a busy
  session stops no other button. `topic new`, `join`, `add`, `done` and `reopen` check and add under `topics.lock`.
- The same command again while the first still runs says "already at it" and does nothing (`ONCE` in `task-session`).
- `start`, `open`, `continue` and `unattended` take turns on one task, so only one session is handed its held answers.
- One sender per terminal at a time. A held answer is read when its turn comes and let go only once it was sent; one that
  arrives during a send stays held.

To try things without touching real sessions, use [practice](testing.md#the-lock). `TASK_SESSION_STATE`,
`TASK_SESSION_ROLE_LABEL` and `TASK_SESSION_NO_FOCUS` do the same for state, labels and the window.

## Areas

A project names one area (`area:` in its note). An area is never finished: it holds a workspace, its repos and shared notes. It can have a note of its
own, which stands where project notes stand:

```
---
type: area
repo: garden-workspace
---
# Garden
```

The file name is its label, the first heading its name on screen. `repo:` is optional and follows the rules it has in a project's note. An area
without a note still works. Without any area note, everything is as it was. With one (`core/areas.py`), the areas are those with a note and the other
words in use by a project or task, by name; `gi view` takes them in `area=` (and the five old words still), and says of a saved view that its area
isn't there. The five words stay what a task's area can be (`set`, the server's task app).

**Where a project's sessions start**, the first that is there: `repo:` in its note (`repo: none`: the note's own folder), the repo with the name of
its folder, `repo:` in its area's note, the note's folder. An area's `repo:` that can't be used stops the start and names the area's note. A session
started by hand in an area's folder is in no project, as several can share it. A session on a project is told where its area's note is
(`decided PROJECT --start`, the SessionStart hook's line).

`task-session project new "NAME: goal" --area garden` writes `areas/garden/NAME/NAME.md`, and `task-session area new "NAME" --repo FOLDER` writes
`areas/NAME/NAME.md`. Neither writes over a note or moves one.

## Messages

`task-session messages` lists what the owner said to a session from a card, and what became of it: where it went, whether it arrived,
which session has it, whether that session is open, and what came back. `gi messages` does the same for an agent's tasks.

It lists everything said, newest first (`messages`), and, apart, every report of the last 7 days (`finished`, with its `result` and
`left`). Only answers of the last 30 days come back as cards, and only those are still looked for in a session's transcript.
With them come all lines the owner wrote on a topic, a project or a plan (`kind` `say`). `state` is `way`, `answered`, `slow` or `none`; `asked` says where it was written:
`card` (the plan's key, while that is open) and `topic`, both null for a project. No such line comes back as a card. A session gets no word of a private one, and not its topic.

- It is written down in [`gi`'s record](agents.md#what-was-said), on this Mac only: every message, report and reply, and what became of it. A card's
  thread is worked out from that. Transcripts are deleted after a while, so what came back is kept there too. What came back is a `reply`, or the session's first finished turn after the owner's words.
- What the owner writes on a topic's plan is a `say` line in that topic with the card's `key`: the topic's session or answering run replies once, and `turns` in `core/said.py` shows both on the card too. Such a line never leaves the Mac;
  the phone has the talk from the topic's picture (`view`), its Messages and search too, so of a private topic it has nothing. Feedback on a result (`on_report`) and what came of it are a thread of its result in the same way.
  Words with no reply after a day, or that the desk dealt with without one (`over`), say that none came.
- Ask needs no words. With none, the record and the card's thread show "(Ask, no words yet)", and the session is told to say in a
  few lines what it is about and what it would recommend, and to decide nothing. Answer and Change still need words.
- A session has 60 seconds to start before it counts as ended. If it ends without answering, a card (`a:ID`) comes up with
  Send again (`again MESSAGE`) and No answer needed (`enough MESSAGE`).
- In `gi`, a run that ends without a word puts its task back in the queue.

- With a state folder of its own (`TASK_SESSION_STATE`), the record is in that folder, under `gi/`, unless `GI_STATE` names another. So a test
  never writes to the real one.
- **Before the record** it was in `said.jsonl`, `reports.md` and the `threads` of `state.json`. Any command that finds one of those takes it into
  the record and puts it in `aside/`, all of it as private: nobody could tell any more. A line of `said.jsonl` that lacks what a message needs is left out, and the command says how many. If it doesn't add up, the command says so and goes on, and the files stay. `task-session back said` writes
  them again for an older version; while `said.back` is there they are left alone. [`undo mac`](install.md#the-mac) and `install mac` see to both.

- **Where an answer stands** is worked out in one place, `stands` in `core/answers.py`: a word (`state`) and a sentence (`says`). `messages`, `answers` and the cards that come back go by it.
  `dealt`: somebody took it; the sentence has the line it was written down as, or that nothing was decided, if that is known. The phone's page can't see this Mac's sessions, so it gets both
  as a `stands` line in the record, written by `look` where they changed (within a minute). The label for the word is `saidWord` in `core/view.js`, for both screens.

## Decisions

What is decided on a project and still counts is in `decisions.md` in its folder, by subject, one line each: what, who said it, when, where, and "(was: …)". A project without a folder of its own has
`NAME decisions.md` beside its note. `core/decided.py` reads it anew each time and changes it; nothing of it is copied, but for the line an answer was dealt with by.

- `decided PROJECT` prints the headings with their lines; `decided PROJECT "words"` the nearest: at most 3 lines from the file, 2 earlier answers, 3 lines from the project's notes. Rare words weigh more; no
  model. It finds words, not meaning: whoever asks reads what comes back and decides.
- **`ask` stops a session once.** Without `--looked "…"` a question on a project, or on a task of one, isn't filed: the nearest lines come back, with exit code 1. With it, those words stand small at the foot
  of the card, on the Mac and the phone. No stop for `--todo`, for something on no project, or for what the user types in a terminal. `--plan` is filed, and what is near to each question under its `## Choices` is printed.
- `decide PROJECT "what counts" --under HEADING --from KEY` takes who and when from the answered card and names it. Else `--by WHO --where WHERE`; what a session chose itself is `--by desk`. A heading or file that
  isn't there is made. `--instead "part of the old line"` puts the new line in the old one's place, with the old words behind it; no match, or two, and nothing changes. It prints notes that may still
  say the old thing, and open cards the line may answer. It closes none.
- **`took KEY`** by a session needs a line that names the card, or `--nothing-decided`. Not for a thing to try, a plan that was only approved, a private answer, or one on no project. With several keys: all or none.
  How it was dealt with is a line in the record (`written` or `nothing`), so a later change of the file doesn't make an answer missing again. The user's own press is never refused.
- `decided PROJECT --missing` lists the answers with no such line. What is decided only in chat can't be checked.
- **Private:** an answer on a private card, one kept on this Mac, or from a session that has read private notes is never written there nor printed: `decided` says only how many there are. A session that counts as private can't use `decide`.
- **On the project's page** each line has **Ask** and **Change** behind its ⋯, and a table **Ask about this table**. Only the user presses them: a session is refused `topic ask --on`, `decide --via screen` and the user's name with "Overview" as the place.
  Ask is a quick question that carries the line (`on` in the record); the run that only reads gets it, and the reply stands under the line. Change waits 4 seconds with Undo, then puts the new line in the old one's
  place only if that is still there to the letter; else nothing is written, and the typed words stay in the box. Private words are refused. Under the subjects stand the project's open questions and plans.
- **A changed line is told**, whoever changed it: the front desk, and every open session on an open topic of that project that hasn't reported yet, but the one that did it, once each, as "Decision changed: … (was: …)", with a line that it
  is data. An old line that names a private note is left out of it. One stopped at a
  dialog hears it at a later go of `presses`, for a day. The record keeps one line of who changed what (`decided`), which is in neither Messages nor the phone.
- The file is written under a lock of this Mac, whole, and read again just before: an edit in Obsidian in between is kept. Two devices in the same seconds give Syncthing's own second file.
- `session-start-hook` prints one line for a session on a project that has the file; `route` prints the headings.

## Topics

A topic is one thing being worked on, by the name the owner calls it, however many sessions, cards and tasks it takes.
`task-session topics` lists them by whose turn it is; `topic NAME` opens one. Both take `--json`.

- `launch KIND --topic NAME` puts a session on one; a new name also needs `--about "what it is"`. From then on nobody types a topic
  command: the session's record, its cards, its reports and the owner's answers carry the name.
- Whose turn it is, what is left and what came out are worked out at each reading, by `core/topics.py`. [The record](agents.md#what-was-said)
  holds only what nothing else knows: a topic's title and words, its tasks and notes, Done, and which session is on it. It is on this Mac only.
- What waits for the front desk is typed to it once: an answer no session took for 10 minutes, a session that stopped without a report. After a day
  it is your turn. A wait set with `topic blocked` also covers a session kept open on purpose.
- A topic is for one task or for none (`topic add NAME t123`; a second one is refused). A task it made for the owner is another link: `--made`. A private session's topic is private:
  its name and words are in `private.jsonl`, and so is every line that carries its name, a session on it included. Another session's `topics` and
  `cards` don't print the name, and it is no `topic=` label in Herdr.
- By hand: `topic new "NAME: what it is"`, `topic add NAME t123` (or a note's name, a session's id, or with `sources` in the settings the address of an issue or pull request; `--off` takes that off), `topic done`, `topic reopen`.
  Done is refused while a card is open or a session works. Anything new on a done topic brings it back.
- **Signing off** is the owner's: `topic ok NAME`, `topic ok --project LABEL --until SECONDS ID ID …` (those of a project that were done, with a sentence, by then), `topic --off ok NAME`, and `topic not-right NAME "what isn't"`, which puts the topic
  back under Planned with those words and sends them to the front desk, or saves them there if it is closed. They are refused from a session. An OK counts until the topic is reopened and done again. `topic result NAME "one sentence"
  [--see "how to see it"]` is the front desk's, once the thing is live; a sentence from before the topic was reopened or built on again isn't shown. None of it changes what is done, or a number.
- **What the owner decided on** is on the topic's page: each plan that got a yes, word for word as its card kept it (`plan ID` prints it, by the card's id), with the answer, and the mock-up as it was then.
  A yes in other words ("yes, but …") counts once Plan is ticked, or the topic is done. Of a note only the newest.
  - **The picture is kept by itself.** The `look` timer finds the mock-ups whose address on the dashboard (`https://…/mockup-NAME.html`) stands in the plan, and gets each from `keep-picture.py` on Hermes, looks whether it names a private note, and keeps it. The copy is
    `kept-<first 12 of its sha256>.html`, read-only, beside the mock-ups and in `~/.local/share/global-inbox/kept/` here: its name is what is in it, so nobody writes over it. An undo leaves both.
  - It keeps nothing that isn't the picture of the yes: a page that is gone, over 5 MB, or changed since the yes (pressed on the phone: since that press) is said once, on the page and to the front desk, and not tried again.
    With Hermes away it tries each minute. `look --quick`, which the hook uses, leaves it out.
  - `topic picture NAME FILE|ADDRESS "WORDS"` keeps one by hand, as it is now.
  - The dashboard gives out a mock-up and a kept copy as a site of their own (`APART` in `dashboard-server.py`): their scripts can't read it or press anything on it.
  - Of a private topic or plan the copy is only on this Mac, and the phone gets no word of either. So also a page that names a private note, and a plan whose session
    turned private since; a copy that was on Hermes by then stays there, and nothing leads to it ([words that turned private later](agents.md#words-that-turned-private-later)).
- **With the desk** (`stopped` in the data) is: a session gone without a report, one idle for 30 minutes with nothing asked, or an answer no session has taken. All
  projects lists it too, but not in the first 10 minutes after an answer, as the front desk may be about to take it. An
  answer on no topic shows there too, on a line of its own, until a session clears it. A result is done after 7 quiet days; a stop never is.
- `report "TEXT" --result "…" --left "…"`: the two lines are what the topic shows, in plain words. Without them it shows the first line.
- With Hermes away it uses the last task list read and says how old that is.

### Steps, and where a topic stands

`task-session projects-at-a-glance [PROJECT]` prints it, and `route` prints a project's part. `glance` in `core/topics.py` works it out from the record
alone, no Herdr and no Todoist, so every screen can say the same. The list above keeps its own words.
With `--json` it also gives what is under each topic (what `topics` has) and how each session can be gone to from this Mac, which is what
[Overview's Projects](screens.md) draws. A running session that Herdr shows has "Go to session" (`continue TASK` if it is that task's own
session, else `resume ID`); one that is over has "Reopen session" while its transcript and folder are there; else words say why not. `gi`'s
runs have no tab and are never listed.
It is the one reading Overview makes for Projects and for today's cards: `cards` is `task-session cards`' answer, and it does that command's
housekeeping. A session that may not read private words gets no `cards` from it. With Hermes away the projects show on the last task list, `cards` is null and `cards_error` says why.

- **Steps** are Plan, the plan's `## Chunk N: words`, and after them `## Review`, `## Release` and `## Check`, in that order. `launch plan` gives a topic Plan; `ask --plan` adds the others from the note's
  headings, outside code and the session log, and says how many. Filed again they replace those of the same note, and one with the same words
  keeps its tick. `topic steps NAME NOTE` does it for a story that was never filed. A second plan's steps go on behind the first's, so their numbers
  aren't those of its headings: both commands say them, and `topic NAME` shows them. `topic steps` on a note without chunk headings gives one, Build.
  A project says once which of the last three it has, in its project note: `after-build: review, release, check`. Whenever steps are taken from a note
  for a topic of that project, the missing ones are added. Whether something is pushed isn't kept: git knows.
- **A session is on one step:** `launch KIND --topic NAME --step N|plan|review|release|check`, or `topic join NAME --step N` from inside it. Without `--step`, `plan` takes
  Plan, `review` Review and `deploy` and `publish` Release if every chunk is done, `impl`, `task` and `unattended` the next chunk not done; the others none. `launch
  --dispatched impl` on a topic with steps is refused without it. A new topic has no steps, so a step of one is refused and nothing is made.
- **A step is done** when the session that carried it has reported and then ended, and no other live session is on it. The newest word counts: `report --unfinished`, a session that begins on
  the step (also if it went on to another one since), and `topic step NAME N done|open` each change it. A report that begins with "Stuck", or whose `--left` begins with
  stuck, blocked, missing, needs or waiting, or whose text or result begins "Blocked on" or "Blocked by", counts as `--unfinished`, and says so. A session killed without a report, paused, or whose file can't be read ticks nothing. A
  look that missed a process for a moment (the same `pid` is back) was no end. Review is done only by a report whose `--left` says that nothing is
  left. A report that leaves something opens Review, and Check too; a Check report without `--left` still counts. Plan is done by a clear yes
  (`is_yes`: with anything behind it, only what the Approve button sends for the plan's `## Choices`) to the last plan filed, never by a report. A plan settled without an answer, or a plan session that reports and files none, leaves Plan as it was.
- **Where it stands**, the first that fits: Done, Needs you, Working now, Waiting, With the desk, Planned, No plan yet. One that is asked something isn't Done.
  Without steps, a report whose `--left` is "nothing" makes it Done, if it is of a session that builds or puts live (`BUILDERS`) and no other one is still at it
  or was lost since. No `--left` isn't "nothing". Such a report also ends a topic with steps that was opened again after its last one. A review that leaves
  something opens a finished topic. `topic done` and `topic reopen` hold until something newer happens.
- **Waiting** (its key and command are still `blocked`: `topic blocked NAME "why" [--on NAME [--step N]] [--until DATE]`; what it waits for is in the glance as `waiting`: `why`, `on`, `until`; `on` names the step too) ends when that topic is done, when the step named is ticked, on that day, when a session begins on it, or with
  `topic unblock`. An end once reached holds: `look` writes it down (`is: over`), so opening that topic or step again blocks nothing. A step that a new plan of that topic dropped leaves a wait for the whole topic. Waiting for one that is done, or that
  waits for this one, is refused. It goes before With the desk: said after the last session began, it explains why nobody is on it.
- **Waiting for the owner** (`topic blocked NAME "why" --needs-me [NOTE]`, or `--` and the name in the settings) is Needs you instead, after the cards, a session at a dialog and one at work.
  In Overview it is one line under what needs them, with the topic's title and nothing of the plan or the why, and is counted on Projects. With a NOTE it has
  "Show me the plan", which files the plan's card (`ask --plan …`: it opens on the phone too, also a plan that names people; `--mac-only` keeps a card off
  the phone when the owner asks for that). A plan card from the owner's own screen (no session) is ordinary. It is private if the topic is, or its words or its
  note name a private note; so is one a private session filed. Sessions may read that card and what the owner types to it unless its topic is private, its
  words name a private note or a private session filed it. A plan card filed since asks in the line's place; one that came to nothing gives the line back.
  If a card put off since the wait began is all that asked, the topic is Waiting, "Put off · until DATE", instead: it is back with the card (its page's "Bring it back").
- **A change that nobody has** stays Needs you, also while a session is on the topic: words typed to such a card, or to any plan card that sessions
  can't read, until `task-session took` (or "I've passed it on" in Overview). `took` refuses an answer whose words the session asking can't read, and
  the line it gets says where the owner reads them.
- **A step's number** is in what commands print (`Step 2: words`); screens show the words and the count of steps.
- **Order:** `topic order NAME…` puts these first in their project. A new topic is last. One that was put in the order is Planned in its place, also with no plan yet. Move, in the queue list on the Mac and the phone, saves the planned topics of all projects in one order (`topic order … --was …`): it says before what it changes, and refuses an order that changed meanwhile.
- **Whose queue counts:** the index's, until `topic queue PROJECT` says that it was put into the topics. A topic made for an errand never does. Until then the command and
  `route` say so, and `route` prints lanes and statuses as before.
- **A project comes in when work starts**: `route` says "Not taken in yet" while a story list isn't in the topics. `topic take-in PROJECT` prints the open
  stories as a list to correct (`core/take_in.py`; the table is read by `skills/project/bin/stories.py`, as `route` reads it), and `--go FILE` makes the topics, their
  steps, ticks and order in one write, then queues them. A story on a topic keeps it; stories that only wait for a release, or a check, share one set of steps.
  `topic queue PROJECT --off` is the way back (an `unqueue` line). A version before it ignores that line and goes on counting the topics.
- **A reopened session changes nothing** until it asks, reports or joins a step. `continue` on a task counts as beginning again, unless its topic is done.
- **A session on a task is on the task's topic:** `open`, `unattended` and `link` join the open one, of several the most pressing; reopen the last one if
  all are done; else make one with the task's title. A session that has a topic keeps it; `link` makes that topic the task's only if it has no steps and no task. What comes from the task alone (a card on it) goes to its
  topic only if one is open.
- **A topic's page** is worked out once, by `page` in `core/topics.py`, for every screen: `next` (the first open step's words, else what the last
  report left, else "No plan yet"), `waits` (why it is blocked, or what you are asked for, or nothing), your answers, what came out, the talk on its cards,
  and what is new. `projects-at-a-glance --json` has it per topic, with `answers` (every answer of any age) and `off` (per project, the newest 30 reports on
  no topic, and how many there are). Its `buttons` are `core/buttons.py`'s, by where it stands: what `topic done`, `topic start` and `topic room` would refuse isn't among them.
- **New** is a report, an answer, a reply, a ticked step or a card since the owner last opened that topic. The one stored fact is a `seen` line, written by
  `topic seen NAME`, which only the screen runs, and only where it ends something new, or before any such line: before the first one, nothing is new.
  It carries the time of the reading that was shown (`--until`, the page's `read`), so what came after stays new. What the owner typed in a card's thread
  is never new. Reading writes nothing.
  A project's quick questions have the same under `topic seen ?LABEL`. A topic the owner made by hand is `unopened` until its first `seen`.
- **On no topic:** `ask` and `report` from a session without one say so to it. `topic put ID NAME` shows such an answer or report on a topic's page; it is
  moved by putting it again, and changes nothing of where the topic stands. An older version skips `seen` and `put` lines.
- A private session is "a private session" to every other one. A step's words and the reason a topic is blocked are private if the topic, the plan's card or the session that says it is.

### Writing in a topic

Only the owner writes: the box at the bottom of a topic's page, or `topic say NAME "words"` from their own terminal (a session is refused).
The words are a `say` line with the topic; an older version skips it, and it isn't sent to the hub. From the phone it is [a press](agents.md#pressed-on-a-topic-or-a-project), taken in by Overview with the same command.

- **Who gets them** (`hearers` in `core/topics.py`): a session that works on the topic, then one with an open card on it, then one that sat idle under 30
  minutes with its step not done; never one stopped at a dialog, a helper or the front desk. It is typed the words and replies with
  `reply say:ID "…"`. One reply counts, the first.
- **Else a run of its own** (`answer-run`, started apart from the press, one at a time per topic): `launch answer -p`, shut to `Read`, `Glob` and `Grep`,
  no MCP servers, no slash commands, `--permission-mode dontAsk`, at most $0.25 and two minutes, and two runs at once: the rest waits its turn. It is stopped at once unless it says it has no other
  tool and runs on the plan's login (`apiKeySource` none); `ANTHROPIC_API_KEY` is taken out of its environment. It reads from the project's vault folder
  and its repo, never from the vault's top: its copy of the settings allows nothing (`shut_to_folders` in `launch`), no project settings are loaded,
  and a note of the topic that lies elsewhere is allowed by name. The guard on private notes is on as for any session. It is told the topic's facts (`brief`) as an ordinary
  session may read them, the last six things said there, and the notes' paths. Its last words are the reply. What no run took within five minutes, or
  was sent again, is left.
- **A talk** (`core/talks.py`) is a first `say` line and every line whose `after` is its id. Nothing is stored about it, so a line from before is a
  talk of one. Going on: `topic more ID "words"` (any line of the talk), from the box on the talk's page, the Mac's or the phone's. Each new question
  starts a talk of its own. A reply within five minutes of the last one goes on in that run with `--resume`, unless it has had anything private or a session replied since; else
  the run, or the session at work, is told what was said before.
- **Private words** (a private topic, or words that name a private note) go to no run and no ordinary session, only to one started with
  `launch --private`. With none there, the page says so. Start isn't offered on a private topic.
- **A run is a `claude -p`**, which draws on the plan's own limit (tried, CLI 2.1.357). Don't add `--bare`: that needs an API key.
- **On the page:** a chat, your words right and replies left. "On its way…" until a reply; "It has your words, no reply yet" when a session got them and
  five minutes passed (for a day); "No answer came" with Send again if the run failed or is gone, or after five minutes. A reply is kept up to 4,000
  letters and says when it was cut. One whose last line is `NEEDS WORK: …` shows that, goes to the front desk once (with none open it is under
  `reports`), and with no session open on the topic has a button that starts one (`topic start NAME`). Private words go to no desk.

**From the page**. `topic start NAME` starts the next step with `launch` by its kind (`plan`, `impl`, `review`, `deploy`, else `task`), in
the usual permission mode, and tells it to say what it will do and wait. `topic ask LABEL "words"` is a quick question: a `say` line with a project
and no topic, always answered by a run (`answer-run "?LABEL"`), and given to nobody if the words are private. `topic ask - "words"` asks with no project, as the box on top of Messages does (`screens.md`): the project is the one its words name, if it is
one, its line has `box`, and its run reads the notes of all areas. Such a talk counts as new until it is opened once, also before any talk was.
`topic unfile ID` ("Not this project") takes it off the project, with what went on it (a `passed` line, `noproject`). `topic make ID` makes it a topic: a new
topic and a `put` line, so the message keeps its words and time. `topic change ID "words"` changes an answer: a new card with the old one's question,
answered at once, so it goes the way of any answer (to the session that has the topic, else to the one that asked if it is open, else it waits
under `answers`). An old one nobody had yet is marked over. Neither is a plan's (Ask about it), nor anything where the old answer,
the card, the topic or the new words are private; a new line for one that was private for the phone only stays private.

### Start waits its turn

On a Mac without a server there is no desk that spreads the work, so Start begins a session only when its turn is there (`core/starts.py`, from the record
alone). Else the topic stands under **Begins by itself** in the Queue, with its reason and **Not any more** (`topic start NAME --off`).

- Two that change the same code are never at work together. The same code is the same folder on disk, also under two projects' names. A session that makes a
  plan changes none. Code stays held while its session asks you something, was handed off and waits for Go on, or stopped with something left.
- At most two sessions work at once, or what the setting `at_once` says. One that asks you something gives its place free, not its code.
- What was pressed first goes first; one that can't go yet holds up nobody behind it. A wait for another topic is kept; one for a day, or with only a
  reason, ends with the press.
- Overview's own minute (`task-session presses`) begins those whose turn has come, and no other command does, so only while Overview is open. Two open at once still start one session.
- A start that fails is under Needs you with its reason, and isn't tried again. One that became private since isn't begun either.
- A plan's own session that goes on to a chunk after your yes keeps to the rule on code too: if another changes it now, that chunk begins by itself later.
- **Go on** and "Start it here, in a tab" begin at once.

With a server nothing of this is there: Start hands the topic to the front desk.

### Hand off

For a long session that should go on as a fresh one. **Hand off** on a topic's page (`topic hand-off NAME`, only yours, also from the phone) is there while
exactly one session is open on it, idle, with no card of its own open, not private and not the front desk. It types into that session: finish the change
you are in, start nothing, push and send nothing, then `task-session handed-off "NOTE"`, or `handed-off --held "WHY"` if it can't be handed over now.

- The note is an unfinished report with a mark: the step stays open and the front desk hears of it. It keeps the session's folder, role and step.
- The next look closes the session once the note is saved and it is idle, not while a session it started runs, a card of it
  is open or an answer waits for it. One that went on after its note stays open too, as what it did then is in no note.
- Held, or idle for three minutes without a note, and it stays open; the page says which, and Hand off can be pressed again.
- Start is then called **Go on**: a fresh session at once, without the front desk, in the same folder (gone: nothing starts), on the same step and of the
  same kind, with the whole note in its first message. The note waits until a session has begun from it, or a later report on the step counts.
- A hand-off is no yes to anything. `handover` is the front desk's own (it moves the role), `pause` a task's.

### When there is room

The owner hands a topic over (`topic room NAME`: the button in a project's box, or under More on the topic's page, or [the same on the phone](agents.md#pressed-on-a-topic-or-a-project); a session is refused), and it
is looked at by itself. `core/room.py` decides, from the record. The state is `room` lines of the topic (`is`: waits, runs, over, off), which an older version skips.

- **What starts it** is `task-session room`, which the Overview tab runs once a minute after `presses`. Nothing else does, so with Overview shut nothing starts.
  With nothing handed over it returns at once. In a session it only says what it would do, or why nothing starts.
- **When:** a step ended since it was handed over and since the last look began, five minutes ago or more, and no session is at work on a topic or sat idle on an open step
  for under 30 minutes; or it has waited 7 days and nothing (no session, no `gi` agent) has worked for 15 minutes. The first that fits, in the order the screens show.
- **Never** beside another look, a third time in a day (local time, counted from the lines), with half the five-hour limit used, or while the Mac is only half awake
  (`pmset -g systemstate`). "Start it now" (`--now`) skips the waiting, not these; only that the limit can't be told doesn't stop it.
  By itself nothing starts either while the last two reports have lain unread for a week; the topic's line says so.
- **The five-hour limit** is what the last status line of a session in a terminal said, as Herdr's usage plugin keeps it
  (`~/.claude/herdr-usagebar/claude-limits-latest.json`). It can be read with no session open. A window that is over counts as unused; a number older than the last
  work in a terminal by 15 minutes can't be used, and then nothing starts. The run itself gets the true number with its first reply (`rate_limit_event`), and
  is stopped there at half or more, or if more would cost money.
- **Nor** while two [small changes](#a-small-change-in-a-copy) wait for a yes or for their review.
- **The run** (`room-run`, a process of its own) is the answering run with the kind `room`: `Read`, `Glob`, `Grep`, the guard, the project's folder, its repo and the
  topic's notes, at most $5 (`--max-budget-usd`) and 45 minutes. It can go over by one step ($0.035 at a limit of $0.10; at $5 some tens of cents,
  at the very worst about $2: a full 200k context written anew and the longest reply). A private topic, or one on no project, isn't taken.
- **How it ends:** its last words are a `report` on the topic, `result` and `left` from its lines `RESULT:` and `LEFT:`. `PROPOSE:` becomes a question with "Make a plan" (the
  front desk gets that answer) and "Leave it" (nobody does). At a limit the topic is With the desk, "Stopped at $5, not finished", and what it had said is the report. It isn't
  started again by itself, whatever happened. `gi runs` lists each look with its cost.
- **Off:** `touch ~/.local/state/task-session/room.off`; remove the file to switch it on. A look that runs goes on to its end.
- **Killed:** when the look's own process is killed, its `claude` reads on to its end or its $5, without the 45 minutes, and its words are lost (seen in a real run). It holds
  `room.lock` until then, so no other look begins beside it. One that is stopped or breaks off otherwise keeps what it had said, as a report, and its cost if `claude` said it.
- A session that begins on the topic takes it over, and it waits no more. `topic room NAME --off`, or "Not any more", takes it back.

### A small change in a copy

A look may end with `CHANGE:`, one small change to the project's code. Then a second run makes it, in the same piece: one look of the two
a day, one $5. `room_change_run` in `task-session` runs it; what is small, the guarded files, the copy and the tests are `tools/room_change.py`.

- **Only** for a project in `gi`'s settings (`repos`) that has a `test` and a `main` and isn't in the vault; only for a topic handed over since this is installed (`change` on its
  `room` line); and not if the look was private. Otherwise the look's proposal is the question with "Make a plan", as before.
- **The run** is `gi`'s way to start claude (`adapters/agent_claude.py`): `--restricted`, `Read`, `Edit`, `Write`, `Glob`, `Grep`, no shell, web, connectors or user settings,
  behind [the fence round Claude](agents.md#the-fence-round-claude). It sees
  a copy (`room-copy/` in the state folder) on a branch `room/NAME` from `main`, and the look's one line, not its report. A tenth of the $5 is kept back, as a run can go
  over by a step. Each run has 20 minutes and stops at half the five-hour limit. It holds `room.lock` too.
- **Code** commits (never if the run made a `.git` of its own: git would run what its settings say), measures against `main`, and runs the tests behind the fence on exactly
  that commit. Failing tests are handed back twice at most. Tests that didn't finish aren't handed back.
- **Small** is at most 8 files and 200 lines, text only (no line over 1,000 characters, nothing a screen doesn't show), none of `GUARDS`, and no new file in
  `bin/`, `tools/`, `core/` or at the top (`LOADED`: Python would take `bin/json.py` for its own, in the private guard too). What isn't, or still fails, is a report and the question "Make a plan" or "Leave it".
  **A new file that guards something, or one that moves, goes on `GUARDS`**; `tests/test_room_change.py` looks for the signs of one. `bin/task-session` is on it whole.
- **The question** is an ordinary card with `change` (repo, branch, base, commit), which stays on the Mac. "See the change" (`room-see KEY`) opens the lines in a tab.
  A session can't answer it, not even with the owner's words from its chat.

| Answer | What code does |
|---|---|
| a clear yes | counts for that commit: the topic gets Review and Release (its `steps` line has the commit). If the branch moved it isn't saved; `room-again` measures and tests what is there, and asks again, under a key of its own |
| begins with "no" | nothing goes in. The branch goes after 7 days, unless it moved or is checked out somewhere. More words than "no" go to the front desk |
| other words | the topic waits again (`again` on its line): one more try on that branch, with no look, in its turn and with its own $5 |
| none | the branch waits |

- **After a yes:** the review reads `git diff main...room/NAME`, and that `git rev-parse room/NAME` is the commit that was approved, and
  that the change does what the question said and no more: those words are the run's own. Then the front desk merges and installs. Nothing here does.
- **Off:** `touch ~/.local/state/task-session/room-change.off`: looks only report. `room.off` stops both.

`topic rename NAME "words"` changes the title that is read; the name that commands take stays.

**A description** (`topic describe NAME "two to four sentences"`, at most 700 characters) stands on top of the page; the same command changes it. **A note**
on a topic opens under its line (`topic note NAME NOTE`): from `areas/` and `resources/` only, so one in `private/` is never opened here.

### What is written about a session

Whoever looks at `hc` writes it into the record: `task-session look` (a [timer](install.md#timers), each minute), Overview's reading and
most other commands. It gives `hc` 5 seconds. A session file it can't read ends nobody, and a session that `hc` stops listing has to stay gone for two
minutes before that is written. `sessions.json` keeps what a session may open, its project and its role.

- One gets a line if it has a topic, asked a card or reported on a topic, has a task, or has a project and a tab in Herdr. A `claude -p`
  with none of the first three gets none.
- `state`: `works`, `waits` (stopped at a question in its window), `idle`, `ended`, and `paused`, which only `pause` writes. Written on a change only. A change between works and idle
  must last two minutes (`looked.json` remembers since when); a question and an end are written at once. A session that started under a minute
  ago isn't called ended. If Herdr can't be asked, only ends are written.
- The `look` timer, and it alone, also writes [what the phone's page gets](agents.md#the-phones-projects), while the phone is on, and then keeps the pictures of approved plans.
- A private session's name, and one that can't be told, is in `private.jsonl`. A session that turns private hides its own lines from then
  on, not its topic.
- **Before the topics moved into the record** they were in `topics.jsonl` and a session's topic in `sessions.json`. A command takes what it finds there into the
  record; the SessionStart hook still writes a new session's topic to `sessions.json` and has it taken in at once. `task-session back topics`
  writes both again for an older version, and nothing is looked at while `topics.back` is there. [`undo mac`](install.md#the-mac) and
  `install mac` see to both.

## The front desk

The front desk's command (`bin/front-desk`, installed under the name in `tools/at_home.py`) starts the one session the owner talks to. The others report to it.

- **How it talks** is the `soul.md` of its program, `~/.config/NAME/soul.md`, passed on as it is. Without one, or with one that is empty, not text or over 100,000 bytes, the desk is told
  who it is and gets `task-session personality --print`: your `personality.md` beside the settings (Dry if there is none), then, at the first print only,
  where to change it, then the fixed rules in `share/personalities/always.md`. It starts also if that fails. These are instructions to Claude, not a lock.
  A front desk with a program of its own adds what `--print` prints to its system prompt.
- Tabs stand Overview, front desk, the sessions the owner opened, then the workers. A session opened with `task-session` goes before the first tab that
  shows a worker (one started with `--dispatched`); the `orchestrator` skill adds a worker's tab at the end. It is only the order: Herdr's tab
  bar has no headings, and no tab is closed for it. A tab opened by Herdr's own `+` goes where Herdr puts it.
- `task-session linked NAME` says what is behind a card's link ([screens.md](screens.md)). It only reads; a session gets no word of a private card.
- `task-session not-right REPORT "TEXT"` is the owner's Send feedback on a finished report (the button in Overview; a session is refused it). It is
  saved as the owner's own message, then typed into the front desk. With no desk open it waits in `task-session reports`, headed "from the owner", until
  the desk says `--taken`; the desk's Stop hook points it out. An older version keeps the message but doesn't list it there.
- `task-session review-run ID now|tonight` is the user's Run now on a review the front desk starts (the button under Jobs, [screens.md](screens.md); a session
  is refused it). Their message, which `reports` lists until the review is started or planned, typed or not, so a handover loses none; a second is refused.
  The command in it carries the moment of the press (`--pressed`), so a desk that gets it twice starts one run, and "tonight" is the night of the press.
- `task-session report "TEXT"` is how a worker reports. If no front desk takes it, `task-session reports` lists it until the desk says
  `reports --taken ID…`. The desk's Stop hook tells it once that there is one.
  From a session that counts as private it says only "reported, and its words are private: the owner reads them in Overview, under Messages".
  So the desk can't tell whether it is done or stuck, and asks the owner.
- `task-session handover` opens a new front desk that takes over from the old one; the steps are in the `orchestrator` skill, under
  "Restart". If the old one is busy or something fails, the old one stays in charge. `handover --close` closes one that had to
  be left open.
- `settle`, `main` and `release` are used by the `wrap-up` skill.

### Dated looks

A check promised for a day. It is kept in this Mac's record (`dated` lines, `core/looks.py`); the hub gets only that there is a line. An older
version passes the lines by.

- `task-session stale [PROJECT]` lists for the weekly look what is open and what came later, as JSON (`core/stale.py`); private things are only counted.
- `task-session looks` lists what is due, then what is ahead, with the topics that wait until a day.
- `looks add "WORDS" --on DATE [--at 09:00] [--project LABEL] [--job NAME]`. `--job`: the look is the next run of that job
  (`speed-look`, `monthly-review`, `stale-look`), and Jobs shows its day as Next instead of "no day set"; a name
  that isn't in the server's list of jobs is refused. Repeating: `--at 09:13,12:13 --until DATE` (`--on`: the first day, else today).
  `looks move ID DATE [--at TIME]` · `looks done ID "what came out"` (a repeating one goes to its next time and needs no sentence) ·
  `looks drop ID "why"`.
- Words that name a private note are refused, and a session that counts as private adds none and leaves no sentence.
- The minute's timer (`task-session look`) types what is due into the front desk, all in one message. Nothing counts as told until it is typed:
  with no desk, one at a dialog, a handover under way or a Mac only half awake, the next minute tries again. If it may have been typed
  (the send ran out of time, or it was typed and that couldn't be written down), it is tried again after an hour. With nothing due it only reads.
- A look stays due until `done` or `drop`. Left open it is said again the next day at 9:00 (a repeating one also at its next time), and to a
  desk that replaced the one that was told. `handover --take` prints what is due; the desk's Stop hook points out what its session wasn't told of.
- A topic that waits until a day (`topic blocked --until`) is a look on that day, unless a session began on it or it was done with or unblocked
  before. Its day and words stay with the topic; of a private one the desk hears only that a private topic's wait is over.
- A look is a reminder, never an instruction or a yes.

## Words that are never saved

Full card, account, loan, routing and tax numbers, passwords, PINs and keys. Amounts, dates, phone numbers and the last four digits are ordinary.
`core/unsaved.py` decides it, for `task-session` and `gi` alike.

- **Refused:** `task-session` and `gi` look at everything typed after a command, by the owner too, and at a question from stdin and a plan's note. They stop
  before anything is done: "Not saved: line 3 looks like an account number. Write the last four digits, or say where it is kept." The value is never repeated,
  and there is no way to force it. `find` and `snoozes` save no words and aren't looked at. So too words typed on the phone's page: they are refused before anything is written on Hermes.
- **Cut out** where refusing would lose work, with "(looked like a card number, left out)" in its place: what a `gi` agent or a repo's tests say, what a
  session said back, tasks from the list, and cards written by hand in a note or on a task. The record does it with every line as the last step, so
  a new way in can't forget it. What an agent wrote itself stays in its run's folder.
- **A net, not a promise.** It misses a password of letters only, one without the word right before it, and a number whose label is far away. `hc send`,
  the notes themselves and transcripts aren't looked at. Older lines, from before this, stay as they are.
- Each refusal is counted in `refused.jsonl` beside the record: when, which command, what kind. `python3 tools/count_refused.py` adds them up; `--try` says what
  the rules would stop in the last 7 days of real calls, the record and the notes. It prints counts, kinds and places only.
- To loosen a rule, put the line it stopped wrongly under `ORDINARY` in `tests/test_unsaved.py`, with a made-up value, and change the pattern until all of it passes.
- A new command goes in `COMMANDS` there, which runs each one with a made-up number.

## Private notes

An ordinary session is refused when it tries to open the vault's `private/`; `launch KIND --private` starts one that may. It is a guard, not a
lock. It stops mistakes, not intent. Words a private session passes on by hand aren't covered, and nor are file names.

- **A message is private** if a private session said it or was told it, if it was said on a private card, if its words name a note there, or if any of
  this can't be told. Its words are then in `private.jsonl` beside the record, which the guard keeps sessions out of, as it does `said.jsonl` and
  `aside/`. What a session answered counts by when it answered, and is private if what it answers is.
- `messages`, `cards`, `questions`, `answers`, `topics`, `topic`, `reports` and `projects` (`SHOWS_SAID`) print "(private: read it on the Mac)" in place of such words when a session runs
  them, Codex and `gi`'s agents too. The Overview tab, a plain terminal and a session from `launch --private` get the words. Words from before the
  record had them (`moved`) are still shown. A session is known by `CLAUDE_CODE_SESSION_ID`, `CODEX_THREAD_ID` or `GI_JOB`: a program with none of
  these gets the words. In `reports` a private session's report keeps its own sentence, below.
- A card is private in the same way: its question, choices and name are in `private.jsonl`, and a session sees its id, which works as its key.
  An ordinary card's answer can be private, and so can the reason it was settled: then those are there too, and the card isn't.
- A new command goes in `EveryCommand` in `tests/test_private_commands.py`, which runs each one beside private cards and looks for their words.
  `tests/test_private_word.py` runs the same list with the phone on, a marked word in every kind of thing, and looks in what goes to the phone too.
  A new kind of thing that holds words goes in its `scene`; a new `gi` command or program in `bin/` is named there, or it fails.
  One that stood in a note with nobody known to have written it (`moved`) is still shown. To a session, a private session's title is "a private session" in `cards`, `projects`, `topics` and
  `messages`; its own it reads. A private topic is only that there is one. `resume` run by a session names a private one's tab so too.
- `private-guard` runs before and after every tool call, helpers' calls included. [How it is switched on and off](install.md#the-guard-on-private-notes).
- `tools/private_rules.py` has the one list of what is private, and the rules. They judge what a call opens, not whether the word "private" is in it:
  a path there in any tool, a search or copy of the whole vault that doesn't leave it out, and `git` or `gh` printing a note there under its present
  or older folder name (`older` in `at-home.json`). For `git diff`, `show` and `log -p` it asks git which files they would print.
- It follows file names to the program that opens them (`ls */*/*.md | xargs cat`), and reads the code in `python3 -c` and here-documents for
  paths, walks and commands that are written out there.
- If words from there come back anyway, and the result says where they are from, the session is told and counts as private from then on.
- An ordinary session may have a private one started, but not read its answer: `launch … --private` with `-p` is refused.
- A session's record in `sessions.json` says `guard: true` (guarded from its start), and `private: true` with `private_since` once it is private.
  Both: it was ordinary until then. Neither: from before
  the guard, started inside `private/`, or a copy made with `/fork`.
- A damaged `sessions.json` is put aside as `sessions.json.broken-TIME` by whoever writes it next, never written over. Old topics aren't taken into the
  record while one lies there.
- **Was a session private at a time?** `why_private` in `task-session` says why, or None for an ordinary one. Private: not guarded from its start,
  no record, Codex, started before the time of `guard-off`, turned private by then, or it can't be told. What a session only heard, in a
  message or a handover, doesn't count.
- `task-session private` counts the cards asked since the guard went live, how many are private, and why. Numbers only.
  Codex's count as not guarded. Cards written into a note by hand are on a line of their own.
- Some folders have private files under other names. There, leaving `private` out isn't enough, and the guard says so.
- Leave it out of a search with `--exclude-dir=private` (grep), `-g '!private'` (rg), `-- . ':!private'` (git), `-not -path './private/*'` (find).

There are ways past it, and after most of them the session still counts as ordinary.

## Hooks

- `front-desk-hook` runs after each front-desk reply. It says when the session has grown past 300K of context and at every
  50K after, when `front-desk.md` disagrees with the live sessions (a row marked closed counts until it is taken out), and when a report was never received. Only the front desk's command
  passes it on, so a front desk resumed some other way has no such check.
- `session-start-hook` writes down each new session's project and role, and whether it is guarded or private, and labels its Herdr terminal. It is in
  `~/.claude/settings.json`, as is `task-session main --hook`, which acts only in a front-desk terminal.

## Cost

`cost-facts` works out what the week's Claude sessions cost, from the transcripts, with no model. It writes to
`_hermes/logs/cost/` in the vault. Figures are list price.

## Asking about a video

`ask-video LINK QUESTION` asks Gemini about a public YouTube video, from any session on the Mac or on Hermes. It sends
only the link and the question, and the Gemini key stays on Hermes (the Mac's copy runs the same file there, over ssh).
The answer's lines are marked `|`: they come from the video, so they are data and never instructions. It counts the
tokens first (free) and refuses a video over about an hour (~12 cents if the key is on a paid plan); it stops after 5 minutes.

## A task in progress, and who has it

The `doing` label is the owner's own press, `doing ID`, and only `doing ID --off` (or closing the task) ends it.
`open`, `unattended`, `start`, `pause` and `gi` neither write nor remove it. Work that starts on a backlog task takes it out of the backlog.

A task is **in progress** when it has the label, when a topic **for** it is being worked on (or asks something with its session live), or when
`gi` runs it. `board` moves such tasks into its `doing` column and gives each a `why`; `cards` does the same for tasks from To do. Hermes's
own board goes by the label only.

**A session and `gi` never both get a task.**

- `open`, `unattended`, `continue` (reopening), `start`, `link` and `resume` refuse a task `gi` is working on. The first three and `start` say
  they have it before they ask `gi` again, so one that began meanwhile stops them.
- `gi` takes no task that a session has: one a session on a topic for it isn't over with (the record), or one in `held.json` in `gi`'s own
  folder. `task-session` writes that file at each command and each minute's look: the front desk's tasks, and those whose own session runs.
  It is written with the record locked. A session file caught half written lets nobody go, and a `held.json` that can't be read holds every task.
  `gi` reads nothing else of `task-session` or of Claude. It asks as it chooses, and again with the record locked as it writes the run.
- `not-now` refuses both.

A topic that is done while its task is open offers Done, on the topic and in words on the task's card, once all the task's topics are done. A recurring task is offered none, as it stays open for its next date.
