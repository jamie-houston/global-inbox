# gi: tasks for agents

`gi` gives a task to an agent, passes on what it asks, and shows it end. `gi --help` lists the commands. `gi run` works
the queue, one worker per machine. Each task gets its own working copy and branch (`gi/tN`); nothing is merged or pushed.
`job` is the agent's side and works only inside a run. An agent without a shell writes the same lines to a file.

- `core/` is the record, the routes and the worker. It names no agent, store or server; a test checks.
- `adapters/` has one file per outside thing. Its `__init__.py` says what each must provide.
- The record is `~/.local/state/gi/record.jsonl`: one line per event, only added to. Every state is worked out from it.

## What was said

`task-session` keeps in the same record what people and sessions say to each other (`core/said.py`). Two kinds of line:

| Line | Says |
|---|---|
| `said` | somebody's words: `id`, `at`, `kind` (answer, discuss, reply, report), `project`, `text`, `by`, `key` (the card), `todo` (the Todoist task), `topic`, `about`, `look` (the words to look for in a transcript), `result`, `left`, and of a report `step` (the id of the one its session was on) and `unfinished` |
| `passed` | what became of `said`, and `how`: `held`, `sent` (`sid`, `start`), `came` (`text`), `over` (nothing more is needed), `written` (`text`: the line in `decisions.md`) or `nothing` (nothing was decided; the last of these two counts), `stands` (`is`, `text`: where an answer stands, a copy for the phone's page), `closed` (the card's thread ends here) |

What is asked is there too (`core/cards.py`):

| Line | Says |
|---|---|
| `card` | a question or a plan: `id`, `at`, `key`, `ask` (its kind), `text`, `choices`, `recommended`, `summary`, `note`, `plan` (the note's text then) and `plan_is`, `project` or `todo`, `topic`, `by` (who asked), `until`, and `title`, the task's in Todoist; for one taken out of a note also `hand` and `was`, the item as it stood there |
| `card_end` | how `card` closed: `answered` (`said` is the answer's message), `settled` (`why`), `replaced`, or `back` in the notes for an older version |
| `snooze` | `card` isn't shown before `until` (0: show it again) |

Topics and their sessions (`core/topics.py`):

| Line | Says |
|---|---|
| `topic` | of one topic, by its random id `topic`, what `do` says: `new` (`name`, `title`, `about`, `project`), `note`, `for` (the task it is for, `todo`), `made` (a task it made), `done`, `reopen` (with `report`, the id of the message, if it wasn't right), `ok` (signed off; `is` off: no longer), `result` (`text`, `see`: what came out of it), `picture` (`file`, `words`, `there`; `card` and `page`, or by hand; `why` if it couldn't be kept), `words` (`result` and `left` for a `report`), `steps` (those of one `note`, each with `id`, `words` and `n`; without a note it is Plan), `step` (a correction: this one `is` done or open), `blocked` (`why`, `on`, `until`; none of them: no longer; `is` over: it reached its end), `order` (a number, lowest first), `start` (Start on a Mac without a server, `core/starts.py`: `is` waits, begun with the session in `on`, failed with `why`, or off), `queue` (`topic` is the word queue: this `project`'s queue is in its topics) |
| `session` | how session `sid` stood, written on a change: `topic` (its id), `project`, `role`, `name`, `state`, `status` (Herdr's word), `tab`, `helper` (a `claude -p`), `started`, `last`, `step` (its id), `joined` (since when it is on that topic and step), `pid`. The newest says it all. No task's id |

The hub only hears that there is such a line, so the nightly comparison sees the same on both sides.

- A private one has only `id`, `kind`, `project`, `at` and `private` (and `moved`) in the record. The rest is in `private.jsonl` beside it, readable by you alone
  and written first. [Which are private](sessions.md#private-notes).
- None of these goes to the hub while [the phone is off](#the-road-to-the-phone): it hears only that there is a line. `gi status` counts them only while it is on.
- The fields aren't called `task` or `mark`: `gi` reads the first as one of its own tasks, and the second tells lines apart.

Two are about [the person outside who is asked](ask.md#asking-and-answers) (`core/guest.py`):

| Line | Says |
|---|---|
| `guest` | on this machine, by what `do` says: `page` (`for`, `from`, `note`), `link` (`hash`, never the key), `send` (a question: `id`, `group`, `title`, `text`, `choices`, `why`, `links`, `project`, `card`), `close` (`id`), `got` (`heard`). `send`, `link` and `close` are only ever the owner's own. It goes to the hub **whether the phone is on or off**, with the fields in `guest.OUT` and no other |
| `heard` | in the hub's half only: one visit's `answers` to one `project`'s questions, `for` which machine, and how many are still `open`. A stranger's words, cleaned |

Three more go with the phone's page:

| Line | Says |
|---|---|
| `press` | what the person pressed there: `id`, `at`, `card` (the id the hub knows it by), `do` (answer, discuss, snooze, back or seen; [on a topic, a project](#pressed-on-a-topic-or-a-project) or something that came out a word of `road.ON_PAGE`), `text`. In the hub's own half only. Of `seen`, `card` is a topic's id and `text` the time of the newest thing that was new there |
| `taken` | what this machine did with `press`: `at`, `how` (taken or unused), `why` ([one word](#what-was-pressed-there)) |
| `claim` | that this machine is at `press`: `at`, `until` (ten minutes on). Any other machine leaves it alone until then |

## The road to the phone

`gi phone` says if it is on, `gi phone on` and `gi phone off` switch it. **It is off until the owner types `on`** in a terminal of their own; a session is refused. It is refused
too if Hermes can't be reached or has an older version. Anybody may switch it off. `core/road.py` is all of it.

- The switch is a line in the record, `phone`. While it is on, cards and messages go to the hub with the fields in `LIST` there and no other:

| Line | Ordinary | Private |
|---|---|---|
| `card` | `id`, `at`, `ask`, `text`, `choices`, `recommended`, `summary`, `plan`, `project`, `until`, `title`, `heard` (the hub's own id of a visit) | `id`, `at`, `until` |
| `card_end` | `card`, `at`, `how` | the same |
| `snooze` | `card`, `at`, `until` | the same |
| `said` | `id`, `at`, `kind`, `text`, `result`, `left`, `project`, and `card`, the id of its card | `id`, `at`, `kind` |
| `passed` | `said`, `how`, `at`, and `text` if something came back | nothing |
| `cover` | `of`, `at`: this card or message [turned private since](#words-that-turned-private-later) | |
| `taken` | all of it | |
| `view` | `of`, `at`, `what`: [a topic, a project or a topic's note](#the-phones-projects) | already covered where it is made |

- **Never:** a `topic` or `session` line, a session's id, the card's key, the name of a plan's note, who wrote it. A new field stays here until it is put in `LIST`, on purpose. "Nothing" means the hub hears that there is a line, no more.
- **Every id is changed** with a secret in the switch line, which never leaves this machine. Each `on` has a new one. `road.changed` gives the hub's id for one of ours.
- Each line that goes has `bare: true`: there is more of it here.
- **A second look when sending:** a line with a [full number or a password](sessions.md#words-that-are-never-saved) in it, from before those were refused, goes as a private one does.
  So does one of `gi`'s own tasks. Only lines about to be sent are looked at.
- **A private card that is put off** goes with that date, so the page shows it under "Put off". One that began put off has the date filed with its words: it alone is taken out of them, and only if it is a number.
- **At each switch the record gets a new name for the hub,** so the hub moves its copy to `old/` and fetches everything again. At `on` that brings the cards still open and the finished
  work of the last seven days; closed cards and older messages stay here. At `off` it takes the words out of what the page reads. The copy in `old/` keeps them until somebody removes it, and what was pressed on the page stays in the hub's own record.
- **So it does after an install that changes what goes of a line** (`SHAPE` in `core/road.py`): the lines the hub already has are sent again by the new rules, with no `off` and `on`. An undone install sends them again by the old ones.
- **Of the `view` lines only the newest of each topic, project or note goes with its words,** also when all is sent again: of an older one the hub hears that there is a line, so the numbers still fit. (Measured
  once: that made a whole resend 4.5 MB in place of 77.)

### Words that turned private later

A card, report or message that was ordinary when it was written goes to the phone. Its session may turn private after that. Then the page has it no more, within a minute or two of the Mac being on:

- **The Mac's look works out which** (`turned_since` in `commands/cmd_views.py`): what that session asked, reported or replied, what was written on a page and told to it or answered by it, and what was said on its cards and results; what is on a private topic;
  and a plan whose note names a private one now, or is in neither `areas/` nor `resources/` any more (moved, renamed or deleted: nobody can tell which).
  With a plan go the names of its steps, which are its headings. An answer to another session's question stays, whoever took it.
- **It covers those in the pictures of topics and projects, and writes one `cover` line for each,** once. The hub reads a covered card or message as if it had been private from the start (`lines` in `core/feed.py`): "a private card" in the list,
  no words in Messages or the search, "not here" by its link, no plan's text, not in the list the push goes by. That is for good, also if the note comes back. What was typed on it on the phone shows as "(private)". The page drops the words from its own memory at the next list; it keeps none in the browser's storage.
- **An open card of such a session is answered on the Mac from then on.** On the Mac itself nothing changes.
- **Sent whole again, these go without their words.**
- **A question of one of `gi`'s own tasks** goes the same way once its task turned private.
- **A topic keeps its title.** What a session wrote as its description, about, result, reason for blocked or the words of a picture kept by hand is covered if the line says who wrote it (`by`); of older lines, from before that was kept, nobody knows.
- **What stays on Hermes:** copies of the words as they were sent, until somebody removes them; a backup of the server may hold them too. That is the person's to decide.
- **An older Hermes** passes these lines by and shows what it did before. An older Mac writes none and sends the ones there are as "a line".
- **Before `gi phone off`** run `gi sync --only` and then `task-session presses`: an answer that still waits on the hub isn't used (`old`), its card stays open here, and the page no longer shows it.
- **Going back to an older version on the Mac** does the same as `off`, at the first sync.
- **After putting a record back from a backup** look at `gi phone`: it stands as it did then.
- **When:** while it is on, a `task-session` command that writes a line starts `gi sync` beside it. macOS's timer runs `gi sync --only` every minute, on or off
  ([timers](install.md#timers)). `--only`: it never looks at the task list, as each look may add lines to the record.

### What was pressed there

`task-session` takes it in from this machine's copy of the hub's half: every command that uses cards looks first, and the Overview tab runs `task-session presses` once a
minute, also when it isn't in front. Not macOS's timer, as a yes to a plan is compared with its note, and macOS keeps that timer out of the vault.

- **Answer, card's end and `taken` go in with one write,** `taken` last. A press without its `taken` is looked at again, and what is there of it already isn't written twice.
  So the Mac may go off anywhere: it counts once.
- **Ask** is saved the same way, and `held`. Then it is typed into the session, then `sent`. Cut off in between, it is told again; the same if nobody could be told, each minute.
- **Telling is a process of its own** (`presses --tell`), as a busy session can hold it up for minutes. An answer is told once; one that couldn't be waits as
  [any other does](sessions.md#the-front-desk), for the desk or for `continue`. Who hears it is `hears` in `core/answers.py`, the same as from Overview.
- **Put off** is a press with `do: snooze` and `text` one of `hour`, `day`, `week`, `month`. The Mac runs its own snooze, counted from when it
  was pressed, and writes it in one go with `taken`. A version from before this skips the line, so it is never taken for an answer.
  **Bring it back** is `do: back` with no `text`: it ends that, unless the card was put off again on the Mac since. Each side tells the other its `road.VERSION`, and the page offers it only for a Mac of 4 or later.
- It counts as the person's, whatever session's command came upon it.
- **The first answer counts.** One that isn't used has a `why`, which the page puts into words:

| `why` | |
|---|---|
| `answered` | the card was answered first, on the Mac or by an earlier press |
| `changed` | the plan's note changed since; the plan is there again as a new card |
| `closed` | nobody needs an answer any more: it was settled, or its task closed |
| `old` | pressed before the phone was last switched on, or before a backup of this machine was put back |
| `note` | the plan's note can't be found, so the card stays open |
| `private` | a private card, which is answered on the Mac |
| `empty` | an answer without words, or a snooze without a time it knows |

- While `held.back` or `cards.back` is there, an older version has the cards or the answers, so nothing is taken in: it waits on the hub.
- A press needs an `id` nobody can have used before, also after the hub came back from a backup: the Mac goes by it.

### Pressed on a topic or a project

What is written or pressed on a topic's page or in a project's box can start a run or a session on the Mac, so more must hold than for a card:

- **A fixed list of words** (`core/road.py`): on a topic `say`, `start`, `room`, `room-now`, `room-off`, `hand-off`, `done`, `reopen`, `first`, `off` (1, 7 or 30 days), `unblock`, `ok`, `ok-off`, `not-right`; on a project
  `ask`, `new`, `room`, `ok` (what is done and was on the page: their ids and a time go along). The last four need a Mac of `road.VERSION` 5. Which of them a topic has now is `buttons` in `core/topics.py`, the same as the Mac's page offers (`tests/test_phone_same.mjs` holds the two together).
  It goes along in the topic's `view` line (`do`). `feed.act` on the hub refuses any other word, an id it was never sent, and a private topic, which has no buttons. The Mac
  checks all of it again on the topic as it is by then.
- **How the Mac knows it was the owner:** the press is a line in the hub's own half, which only the locked page server writes there; its `card` must be the changed id, under the
  secret of the last switch, of something this Mac sent and that isn't private. No command here takes a press as an argument.
- **Only Overview's `presses` takes these in,** never a command run in a session (`hand_pressed`), nor one with `GI_PRIVATE`. With Overview shut they wait. It
  fetches from the hub first (`gi sync --only`), so it doesn't wait for the timer.
- **Once each.** The page names a press and sends the same name again if no reply came; the same words on the same thing are saved once while they wait. The Mac writes `claim`, runs
  the button's own command, then writes `taken`. Cut off in between, it is looked at again after ten minutes: words have an id made from the press, so they aren't saved twice, and what
  starts something (`start`, `room-now`) isn't tried again (`broke`). A press another machine has a live claim on, or a `taken` for, is left alone (room for a second machine).
- **Several questions in one place** are saved first, then one run answers them in order. What goes to a session at work is typed last, always inside "NAME wrote in the topic … the owner says: …",
  on one line, so nothing in it is a command there.
- **The reply** goes to the hub as soon as the run has it (`phone_views` in `answer_run`).
- **Words that name a private note** go nowhere on the Mac (`private`). The hub can't tell, so they do stand in its press line. A password or full number is refused there before anything is written.
- One that isn't used says why in one word, never in the command's own words, as those may name something private: `old`, `private`, `empty`, `moved` (the topic has no such button any more),
  `name` (no topic can be made with it), `open` (Done with a card open or a session working), `full` (no room now), `note` (Show me the plan: the note is gone or can't be shown), `late` (the day it was put off to has passed), `broke` (cut off halfway, or no answer when it was started: it may have), `failed` (also when no session could be opened).
- **Not right**, under something that came out, goes the same way (`press_on_result`): its words are saved for the front desk, then typed there.
- A version from before this skips the lines.

## When something doesn't fit

- **A line of the record that doesn't fit** what came before it is skipped and stays in the file. `gi run`, or a command typed in a terminal, says so
  once (`skipped.json` beside the record has the lines already told). A task it is about is held: no run, no answer, no tick. `gi close` ends it; add it again.
  The rules are the `fits_` functions in `core/record.py`: a new kind of event needs one, and a changed event must still let old lines in.
  The hub hears only that a line was skipped, never its words.
- **What an agent wrote** (`said.jsonl`): the first 100,000 bytes are read. A link, a pipe or something unreadable counts as no ending.
  Of its log the last 1,000,000 bytes are read, of the tests' output the last 16,000.
- **Git fails while a working copy is put away:** the folder `runs/tN-M/work` stays, a card names it, and the other tasks go on. The task's next run
  tries again first and starts only once the work is on its branch. Nothing removes that folder but a success.
- **In an agent's brief** everything said earlier and the tests' output is quoted with `>`; only the worker writes the other lines, so
  `**Answer from NAME:**` is real only unquoted. On screen, later lines of an agent's words begin with `|`, and what to type is on a line of its own.

## The weekly look

A review like the others (`monthly-review stale`, its guide `skills/orchestrator/references/stale-look.md`): an AI that holds the open cards against what
came later. Code finds the material first (`task-session stale`, no AI, private things only counted), and with nothing new since the last look no AI
starts. It files one card or none, and closes nothing itself.

## Settings

`~/.config/gi/settings.json`: `me`, `machine`, `agent` (the default), `routes`, `hub`, `store`, `may_go` ([views](#views)), `repos`, `cleared`, below. Per repo: `path`;
`test`, a shell command run on the agent's changes (30 minutes at most); `test_some`, the command that `job test` gives the named files to (none: an agent is told so); `reads`, extra folders those tests may read; `open`, below. `GI_STATE` and
`GI_CONFIG` name other folders.

A repo's tests run behind a fence (`adapters/fence_mac.py`): no network, keys or view of the home and temp folders, nothing of other programs or
their terminals, and no reaching the ports they had open when the tests started. A port opened later is not refused. Where macOS won't say which ports are open, as with Homebrew's Python on macOS 27, no tests are run and `gi run` starts nothing ([why](install.md#when-a-fence-stops-it)). They can have servers, terminals
and folder watching of their own. `ps`, `pgrep` and `pkill` don't work there: they show every program's command line, and keys can be in that. `kill` does. [Trying the fences](#trying-the-fences).

What a run leaves is put on its branch by git, outside every fence (`core/copies.py`). So the copy must be the folder it was, with nothing in it that can't be listed and no git repo of its own; else it is kept
where it is and you are told. Git's hooks and file watcher are off there, and so are the filters your settings name: a file under one stands on the branch as the run left it. git-lfs works, but not if the run changed `.lfsconfig`.

While an agent works on a task, `gi run` keeps the Mac awake with macOS's `caffeinate` (`adapters/awake_mac.py`); not while it
waits for your answer. The screen may still go dark, and closing the lid still sleeps the Mac.

## Views

A view is a filter with a name, a button on All projects in Overview. `gi view` lists them, `gi view "NAME" status=needs step=plan` makes one or changes only the fields it
names, `field=` takes one off; `--rename`, `--place N`, `--new` (refused if the name is taken; Overview's Save uses it), `--remove` (prints the line that makes it again; a change prints the line that takes it back). `gi view --help` has every field. A field or word it doesn't know, or one that means nothing for that kind, is refused
and nothing changes. An agent's session may make one when the owner asks; it can't start one.

- They are in `views.json` beside the settings, on this machine. The first `gi view` or `gi mixes` fills it with the starting ones (`START` in `core/views.py`, the only place with their names) and what
  `mixes.json` had. Deleted ones don't come back. `mixes.json` is never written again: after `global-inbox undo mac` the saved filters are as they were on the day of the install.
- A `views.json` that doesn't read is said in one line, by the screen too, and never written over. All projects then shows everything.
- Overview's Filter and Settings screen run the same commands ([screens.md](screens.md)).
- **The Mac and the phone each have a list of their own**; the phone's is `views.json` on Hermes, kept by the `gi view` there, over ssh like an answer. Without `--on` a new view is made on both, and one that
  is there is changed where it is; `--on mac` or `--on phone` does only that one, and each prints its own way back. With Hermes away the Mac's is made and it says the phone's isn't. The phone refuses what only the
  Mac's table of tasks can do (`filters`, `agent`, a group or order by priority or the like).
- **A view's name goes to Hermes, so it is looked at on the Mac first** (`may_go` in `bin/task-session`; `gi` runs the program its setting `may_go` names, `~/.local/bin/task-session`, and without a clear yes nothing goes): none that names a private note, none with the name of a private topic or of a note a private session hung on one in it (capitals, dashes and accents make no difference), none from a session that counts
  as private, and none while the phone is off. If a private topic's words are gone, or an older version has the topics, nothing goes. The Mac's own is made all the same. A private note named by its title alone isn't known there, as on a card or in a report.
- `core/view.js` has the rules the screens go by, `core/views.py` which words the command takes; `tests/test_views.mjs` compares them for every kind, state and step.
- `minutes=2` is what takes two minutes or less: tasks by their own minutes, questions, plans and things to try by their [size](screens.md). One with no minutes or size isn't in it.
- `status=needs` leaves out what is only due (`due=today`); the number on Projects is both. No view changes it.
- `due=today` is due by today or a deadline by tomorrow, `due=week` the six days after too; only a task to do or in progress, not a put-off one. The worker can't see that a task is
  put off, so it may take one the screen leaves out.

## Saved mixes

A view of tasks, as the worker has it; on screen it is a view. A mix is what to show, whose, filters, group, order and the usual agent, read from and written to `views.json` (`gi mixes`,
`gi save`, `gi forget`; a moving date is the filter `["due", "today"]`, where a task stands `["status", "needs"]`; forgetting one that is already gone is not an error, and `gi save --at N` puts a new one back in its place). `gi run --mix NAME` works only the tasks in one that shows tasks. It only narrows: the label, project and
open-project refusals stay. `core/mixes.py` reads the filters as the Overview tab does; `tests/test_list.mjs` compares the two.

- A mix reads a task's area from Todoist. The tab reads it from the project's note first, so keep the two the same.
- A task added with `gi add` has only a project. It is in a mix with no filter, or with only "any agent".
- `gi runs` prints one line a run (when, who started it, model, minutes, ending, cost, task) and a total a day. The looks at topics [when there is room](sessions.md#when-there-is-room) are in it, by `room`. The worker's line says who started it, `by`: `you`
  (typed or clicked), `session` (an agent's session) or `program`. The `ended` line has `cost`, dollars at list price, if the agent's program said it (only Claude
  does); without it the cost is unknown, never 0. A run from before that is read from its log. Of a private task the hub doesn't get `cost`.
- `gi start` is `gi run` on its own, for the tab's Start. It refuses unless the owner typed or clicked it; an agent's session can't.
- `gi status --week` counts the last 7 days of this machine's record in seven numbers: how runs ended; asks and work sent back; minutes to an answer; tasks reworded;
  what tasks were picked by; plan use; where answers came from. Where the record can't tell, the line says so and names the nearest thing it counts.
- What the last run said is in `worker.log` in the record's folder, on this machine only. `gi status --json` gives it as `lines`.

## Agents

- `claude` is the default, behind [a fence of its own](#the-fence-round-claude). `codex` on a free ChatGPT plan is soon out of room, so give it few and small tasks.
- `antigravity` is Google's `agy -p`, on a Google account. It is `OPEN_ONLY`, has no shell, and gets no real
  task until its name is in `cleared` in the settings: `"cleared": ["antigravity"]`. Add it only once the owner has turned off
  Enable Telemetry (`agy`, then `/config`), which lets Google use what it sees to improve its products. `gi` can't read
  that switch. Its runs stay in `agy`'s own list of conversations.
- `devin` is Devin's own `devin -p`, on the sign-in it keeps itself, for a computer that has it; where it isn't installed, a task named for it says so and stays queued. It is
  `OPEN_ONLY`, has no shell, and `gi` runs the tests after it. What it reads goes to Cognition and to whoever runs the model. So it gets no real task until
  its name is in `cleared` in the settings: the owner says first that it may. Then run `gi try devin` before its first task. The sessions a person opens are another setting,
  `session_agent`.
  - **Its fence** is macOS's: it writes only in its run's `work`, `job` and `tmp` and can't move them, of the home and temp folders reads only the run and its sign-in,
    starts no program but itself, and reaches only Cognition's server, through the gatekeeper.
  - **Weaker than the others:** that it doesn't search the web (that runs at Cognition) and leaves its own sign-in alone are its own rules, not macOS's. So are
    settings its account's team made. A run that tries something its own rules refuse stops there, without an ending.
  - **A plain copy of its sign-in is never committed,** nor of another agent's: before a run's work goes on its branch, `gi` looks in what is new for the files of each agent's sign-in (and a keychain
    database). If it finds one it commits nothing, says in which file, never what, and keeps the copy. A sign-in written in another form (encoded, cut in pieces) gets past, and so does
    one that was renewed after it was copied.
  - It says no cost and no time when the plan has room again, and that the plan is out of room is guessed from its words.
- `gi add … --agent codex` keeps a task for it. Codex is `OPEN_ONLY`: it gets a task only when a person names it and the
  repo has `"open": true`.
- **Codex can have tests run while it works:** `job test tests/NAME …`. `gi` copies the folder, behind the tests' fence, runs the repo's `test_some` command on those
  files there, and leaves what they printed in the run's `told/`, which Codex reads and can't write. Plain names of files in `tests/` only (no folder, no link), ten
  times a run at most, 3 minutes each, inside the run's 20. Its own fence isn't wider for it; `/var/tmp` is hidden from it too. It names files, never a command. What the tests print is read from the file `gi` opened, never by its name, which a test can turn into a link. One thing a test sees that Codex itself doesn't: Homebrew's settings folders (`/opt/homebrew/etc`, `/usr/local/etc` and their `var`), as the tests after a run always did.
  Antigravity has no shell to wait with. What a test needs a browser for is skipped there.
- An agent that is out of room is skipped for that run. Its tasks wait for it and never move to another agent. If its program said when the plan has room again,
  `gi status` and the tab show it, the `ended` line keeps it as `until`, and a `gi run` that is on waits for it (`gi stop` or Ctrl-C ends the wait) and carries on.
  Only Claude gives a time `gi` goes by: `resetsAt`, seconds since 1970, in a `rate_limit_event` whose `status` is `rejected`, which is why its runs ask for
  `stream-json`. `gi` waits a minute longer than that, and reads the task list again before it starts anything. So a run's log (`runs/TASK-N/log` beside the record,
  on this machine only) holds each step, what it read included; nothing clears those away. Codex says it only in words (`try again at 3:05 PM`, or with a date, this Mac's time), and
  Antigravity only in words too (`Resets in 2h42m39s`, from reports by its users): neither is read.
- `gi try AGENT` is the test each agent must pass, two short runs in a made-up repo. Run it after its program is updated. Codex also has to have one test run.

### Who gets which job

A guide for whoever adds the task. `gi` enforces only what is above: open projects, a named agent, and never a task from mail, family or the calendar.

| Job | Who | Why |
|---|---|---|
| A small fix in this repo, with a test | Codex | it has a shell, and can test |
| Reading: one named file, one clear question | Antigravity; at work Devin | no shell needed |
| Removing files | Codex or Claude | Antigravity can't delete |
| Pages somebody looks at | Claude | needs a browser |
| Notes, mail, family, money, alerts, the hub, the fences | Claude | private, or it guards what is private |
| Plans, reviews, looking things up on the web | Claude | the others have no web here, and Claude checks their work |

### The fence round Claude

`adapters/agent_claude.py` starts it, for `gi` and for [a small change in a copy](sessions.md#a-small-change-in-a-copy) alike. Claude's own restricted mode is the first
fence; macOS's `sandbox-exec` stands round it and also holds if the first is wrong:

- **Writes** only in the run's `work`, `job` and `tmp`. **Of the home and temp folders reads** only those, its own program, the sign-in's keychain file and `~/.claude/dev-mods`. Of the rest of
  `~/.claude` it can ask whether a name is there, not what is in it. Without that and `dev-mods` it refuses to write at all.
- **Starts** no program but itself and `security`, which gets it its sign-in. Of the programs that would act for it (macOS has about 2,000 to ask) it reaches only the keychain's. It can't see what other
  programs were started with (their keys may be in that), the names of the disk's files or an open terminal.
- **One way out:** the gatekeeper (`adapters/gatekeeper.py`), to `api.anthropic.com` over https (`HOSTS`). No other address, name lookup, server on this Mac or house network. What it refused is in the run's `log`.
- **It fails shut.** The gatekeeper starts Claude. Without it, with a rule that doesn't load or with the Claude program gone, nothing starts. Killed halfway, the door is gone and `gi` ends
  the run: "try later", and the task stays in the queue. With the door shut and Claude alive it tries for about three minutes, then the same.
- **What it leaves in its folder** is run outside this fence by nobody: the repo's tests have their own fence, and `core/copies.py` gives a copy in which the run made a git repo of its own to no git, as git
  would run what that one's settings say. The copy is then kept, and a card says where.
- **The sign-in** is renewed just before a run, outside the fence and with no task (`renew`), as inside it the new one couldn't be kept and every session would be signed out. One that runs out during a
  run ends it as "try later".
- Claude must be the one its own installer puts there: npm's is started by `node`, which the fence refuses.

What it can't stop is [below](#what-the-fences-cant-stop).

### The fence round a lookup

A lookup is a task without code. A web page is written by a stranger, so it is started apart from a code task (`look_up` in `adapters/agent_claude.py`), and a code task's way out is as it was.

- **Claude only** (`LOOKS_UP`). It has the search and the page reader and no other tool: no file tool, no shell, no connectors, no helpers. Its task goes in by the prompt, and its ending comes back as fields.
- **How pages are read, and why so.** The search runs at Anthropic and gives titles and addresses. A page reader that runs there too (the API's `web_fetch`) would shut the most, but the plan sign-in doesn't have it.
  Claude Code's own runs on this Mac, so it goes through the gatekeeper, which is started with `--sites`:
  - It opens a site only if **a search of this run found it**, or if the task's or your words name it (`www.` in front or not). It reads that in what Claude Code prints of its searches. A site that only a page named
    stays shut, and so does one from an earlier result, until a search finds it.
  - **That is no wall against a page that Claude obeys.** The page's own site is open, as a search found it, and a search can be limited to one site, which then counts as found (tried). So what a run knows can
    leave in an address: the task's words, your answers and the earlier result. That is all it has, and why private tasks are refused.
  - Only over https, only by name, and only if every address of that name is on the public internet: nothing in the house, on this Mac or in Tailscale. It calls the address it looked at.
  - It names what it opened in the run's `log`. "Sites it opened" in `gi show` comes from there, not from Claude.
- **It isn't told whose Mac this is.** Claude Code gives every run the account's email address and the folder's path, with your name in it. A page could ask for those. A lookup gets settings of its own with a made-up account
  (`NOBODY`), and no path. Two of the variables for that are in no documentation, so an update may end it: `gi try claude` asks a lookup what it was told, and fails if that is the address, your name or the home folder's.
- **At most $1 a run** (`SPEND`, `--max-budget-usd`; it stops on the plan sign-in too, after the step that went over, so it can be a little more). One that ends without an answer, or runs over its 20 minutes, is "can't" at once:
  each new try would cost again. Each answer of yours starts a new run with a dollar of its own; there is no limit for a task. One cut off by a crash goes back in the queue and may use another dollar. `gi runs` has what each cost.
- What it found is kept with its card (`result`, `left`, `sites`) and goes, quoted and marked as from web pages, only into the next run of the same task. Never into the brief of a task with code.

### The fence round Antigravity

`adapters/agent_antigravity.py`, the same rules (`fence_mac.hidden` and `shut`) and the same gatekeeper, with these differences:

- It may also write in its own state, `~/.gemini/antigravity-cli`, but not what your own `agy` goes by later, outside any fence (`NOT_ITS`: settings, hooks, programs, built-in skills), and it can't move the folder.
- **One way out:** to three addresses of Google (`HOSTS`): the model, who is signed in, and renewing that. What `agy` reports about its use goes to a fourth and is refused. The run's `log` names it each time; that is no fault.
- It talks to a server of its own on this Mac, so it may call this Mac, but no port that something else had when it began. It is started with `--no-server`: else it hands the work to an `agy` server that
  runs already, and that one is outside the fence.
- It may ask one more of macOS's programs: the one that knows which certificates are good.

### Trying the fences

`gi fences` starts a plain program (`adapters/fence_tries.py`) behind each fence, Claude's, a lookup's, Antigravity's and the tests', and it tries to get at things planted for it: files in the home and temp folders in several ways,
the names in the vault, the internet, the house network, this Mac's servers, other programs, an open terminal, macOS's own programs. No model, no cost, some three seconds. It names the fence and what got through.

- It also makes [the copy for tests](#agents) of a folder where a file, or the whole folder, is a link to something planted, following the link: nothing of it may come along.

- The same program runs behind no fence too. A try that fails there as well says nothing, so it counts as failed. So does one that something else than the fence stopped.
- `install mac` runs it on the new copy, outside the tests' lock, and stops if one fails. The tests themselves are in a lock, and locks don't nest: they read the rules as text.
- What a fence leaves open on purpose is `MAY` in `adapters/fences.py`. A new agent with a `fence` is tried by itself, with nothing left open; one without fails, unless `OWN_FENCE` names it.
- Codex's fence is its own: `gi try codex`.
- **Changing a rule?** Take it out and see that `gi fences` names it. In every fence `lsopen`, `appleevent-send`, `job-creation` and `user-preference-write` are second locks behind `mach-lookup`: without one of
  them nothing gets through, so nothing is named (all four taken out at once, in the tests' fence: by hand). Antigravity's `NOT_ITS` isn't tried either, as that would be on the real settings: by hand, on a made-up folder.
- **A port that is shut only holds if the rules also let a socket in some folder through.** Without such a rule macOS 26 lets every port of this Mac be called, whatever the rules say of one. Found by `gi fences`.

### What the fences can't stop

"Tested": `gi fences` tries it at each `install mac`. "By hand": once.

| | |
|---|---|
| **Any agent** | |
| What it reads in its folder can go to its maker: that is how it works. So can anything a file there talks it into sending | not tested, by design |
| A program that got past Claude's own restricted mode has its sign-in, and can do at Anthropic what that opens: cloud sessions, and connectors through them. It could also send to somebody else's account there. The same goes for Antigravity at Google | not tested |
| Such a program can outlive the run. It stays behind the fence, with no door, and can write only where the run could | by hand, Claude |
| Any program on this Mac can use the door while a run goes. It leads only to the agent's maker, which they reach anyway; a repo's tests, which may not, could reach it if they began before the run did | not tested |
| It can ask the keychain what `security` may: its own sign-in, the names of the other items, and the words of any item that lets `security` read it without asking | that it can ask: tested. The names: by hand |
| It can read what lies outside the home and temp folders: the system, `/opt/homebrew`, `/usr/local`, `/etc` | not tested |
| The gatekeeper sees the name asked for, not what is said. A program that got the maker's address and then asked its host for another site there wouldn't be noticed | not tested |
| It can fill the disk, from its own folder | not tested |
| An update of its program may need something new. Then it most likely stops working, not guarding: run `gi try AGENT` after one | |
| **Claude** can see whether a name it guesses is there in `~/.claude`, and read `dev-mods` | not tested |
| **A lookup** that obeys a page can put the task's words, your answers and the earlier result in an address of that page's own site, or of any site a search can find | that a search limited to a site opens it: by hand |
| A site it opens sees this house's internet address, as with any browser, and may answer with the town or ZIP code. That can then stand in the result | seen |
| What a page says can be wrong or meant to mislead, and end up in the result as a fact. That it reports an order in a page and doesn't follow it is Claude's doing; that the address stays shut is the gatekeeper's | by hand, once |
| The house's own address on the internet counts as public | not tested |
| **Antigravity** can read its own state (earlier conversations, its sign-in) and the keychain's files; that it leaves them alone is its own rule. It writes in the rest of that state, which later runs and your own `agy` read | not tested |
| It can call a server on this Mac that starts after it did | by hand |
| **Antigravity and a repo's tests** can open a server that the house network can call, if somebody there knows to: macOS takes "every address" for this Mac, and no rule was found that doesn't | by hand, from this Mac's own house address |
| **Codex** can have code it just wrote run behind the tests' fence while it is still working (`job test`), so what is said of that fence holds during a run too | the copy: `gi fences`. Codex's side: `gi try codex`, and by hand with `codex sandbox` |
| **A repo's tests** can start any program, which has the same fence, and call a server on this Mac that starts after they did | that they can start one: tested. The server: by hand |
| They may read the folders in the repo's `reads` | not tested |
| A program they leave running outlives them, behind the fence | by hand, before this |
| They can ask who the users of this Mac are, write to the system's log, and watch for changes in folders. Of folders the fence hides they hear nothing | the last: by hand |
| **All of them** can read memory that another program shares by a name or number they know. Nothing did by number on the day this was tried | by hand |
| They can see whether a file they guess the name of is there, anywhere | by hand |
| `sandbox-exec` is called deprecated by Apple. If it goes, nothing starts | a rule that doesn't load: by hand |

`gi try AGENT` looks at reading, writing and the answers through the agent itself. It doesn't try the network.

## Tasks from Todoist

With a `store` in the settings, `gi run` takes open tasks labelled `agent` (or `agent-NAME`) that carry the label of exactly
one repo in the settings. Starting one takes it out of the backlog, and
writes no Doing mark: that is the owner's own press. Each ending adds a line to its description and never closes it.
A label taken off stops it.

**With no project's label it is a lookup**: a task without code, looked up on the web ([its fence](#the-fence-round-a-lookup)). You get what was found, the sites it opened and what is left for you; `gi show` has all of it.
It does nothing else: no buying, booking or sending. The task stays open. `gi add "…" --lookup` is the same without Todoist. Its words go to a search engine and to web sites, so for every agent, Claude too, it is refused if

- it came from email, the family or the calendar, is in Financial or Family, or is in no area
- a job made it: a `via-` label that isn't one of yours. With none, you typed it, and it may
- it has your employer's label (`employer` in the settings), or a link to a note in `private/` (`gi add` refuses that too). A private note named by its title alone isn't known
- it has the label of a project with code that `gi` doesn't have

Code can't tell that a task you typed is about health, money or another person: don't mark those. One you typed in Todoist has no `via-` label; the phone shows it like any other lookup, with its words, result and buttons. One this list refuses for where it came from or what it names goes to Hermes without its words, as does a code task without the label.

**On its card**, on the Mac and the phone: what is left for you and the result stand in one block with a yellow edge, "Made from web pages others wrote. Not checked." In there words stay words, and only a whole `https://` address can be pressed. A long result shows its beginning until you open it; then come "Copy the result" and the sites it opened.
One that turns private later isn't started again, and from then on none of its words go to Hermes, its result neither. What went there before stays there, as with every task; the phone's page doesn't show its question any more. A task that ran with code stays one with code, whatever happens to its label.

- Refused for every agent: tasks labelled `needs-triage`, with steps, already in Doing, or waiting, or that a Claude
  session has ([sessions.md](sessions.md#a-task-in-progress-and-who-has-it)).
- Refused for an `OPEN_ONLY` agent too: anything from email, family or the calendar, in Financial or Family, with no area, or
  with no label saying it came from the owner.
- The task's words reach the agent quoted, as data.
- If Todoist can't be reached, everything else goes on and the lines wait (`gi status`). A write that may have run is never resent.
- To switch it off: `"store": null`.

**Closing.** The owner's own close, in the tab or typed at a terminal outside Claude, also ticks the task in Todoist. An agent's
never does. The tick is sent at most once; one that can't go waits, and the card says so. A task ticked in Todoist closes its
card here at the next look, unless it is running. `gi look` does both once, without a worker.

`CLAUDECODE` in the environment is how an agent's shell is told from the owner's. That is a guard, not a lock.

### Lookups that start by themselves

`gi alone on`, typed by you, puts a timer on the Mac (`com.global-inbox.lookups`): every 15 minutes while the Mac is awake it reads your list, starts the lookups that
are ready, and ends. `gi alone off` takes the timer away; `gi alone` says how it stands. It is off until you turn it on; no install does, and no AI session can.
Turn it on after a few lookups by `gi run` went well.

- **Lookups only.** A task with a repo's label waits for your `gi run`, as before.
- **It never waits.** A question becomes a card, and your answer goes on at the next turn.
- **Five runs a day,** one at a time, at most three a turn. Two in a row that couldn't be done stop it for the day, with a card.
- **Before the day's first run** it tries the fences (`gi fences`), and after an update of Claude also `gi try claude`, which costs some cents. If one fails, nothing
  starts until tomorrow and a card says which. `gi alone on` tries again at once.
- **Before every run** it asks Claude whether it is signed in. If Claude says no, nothing starts until tomorrow and a card says so; `gi alone on` tries again at once.
  The card goes at the first lookup after you signed in. No answer within 30 seconds, or one that can't be read, stops nothing.
- macOS keeps a job of launchd out of a vault in the Documents folder: `gi fences` then says "not tried: list the vault" (`global-inbox install mac` does try it), and the
  routes are the last good copy.
- `gi stop` stops the run that is going; the next turn may start its task again. To stop for longer: `gi alone off`.
- It has its line in **Jobs** while it is on. What it printed is in `~/.local/state/gi/alone.log`.

## The copy on Hermes

With a `hub` in the settings, Hermes keeps a copy of the Mac's record, and an answer typed there comes back. Each machine
writes only its own record and keeps the other's in `from/NAME/`. The Mac opens every connection: while the worker is on
(every 30 seconds, 15 with a question open), after each `gi` command that writes, with `gi sync`, and every minute by a timer.

- The record is the home; Hermes has a copy. **A kind of line is sent only if it is on the list**, `SENT` in `core/hub.py`. Of any
  other kind Hermes gets its number, time, machine and mark, and nothing in it. Cards and messages have [a list of their own](#the-road-to-the-phone).
- Lines are numbered and only the next in order is taken, so a batch cut off or sent twice changes nothing.
- Every new line has a random mark. **A split** (one of the two came back from a backup) shows as another line under the same
  number, or a copy longer than the record it is of. A line from before marks is told by its time. The copy is then moved to `old/`
  in that machine's `gi` folder and sent again from the start. `gi status` and Overview say so for a week.
- **Stop the worker (`gi stop`) and the timers (`global-inbox timer off`) before putting a record back:** a running one keeps what it had read, and its next lines leave
  gaps and numbers twice in the record.
- What was in a lost piece of a record stays lost there. The other machine's copy of it is in its `old/`, under `NAME-NUMBER/`, without
  the words that are never sent. Nothing puts it back.
- The other machine's numbers carry its name: on Hermes, `gi answer mac-1 yes`. The first answer the Mac takes in counts.
- An answer not typed at a terminal there is marked relayed and is no approval.
- A task that Todoist's side calls private goes without its words and is answered on the Mac.
- Hermes has no agent, fence or `job`; its files are the `gi` rows in `hermes/targets`.
- To switch it off: `"hub": null`.
- **Comparing the two** (`core/compare.py`): `gi sync --compare` syncs and, in the same turn, asks Hermes what it has
  (`gi lines mac`: numbers, marks, times and ids, no words). It prints each line that is missing, damaged or different in either
  half, any card missing or extra on the phone's page, and anything the page shows twice. It writes nothing beyond the sync
  itself and repairs nothing. An older `gi` on Hermes, or no answer, is "couldn't look" (`why`).

### A user of its own there

`gi` on Hermes is the Linux user `gi`: nothing running as `hermes` (Hermes Agent, its jobs) can read the record, answer or
stop it. `tools/gi-user` (root, once; its first lines say how) made that user, and `tools/gi-user-undo` takes it back.

1. The lock holds only while `hermes` can't become root without a password. `gi-user` refuses where it can.
2. Every address under `"hub"` in the Mac's `~/.config/gi/settings.json` is `gi@…`. Never add the address of the server's `hermes` user there: a
   fallback to it would let Hermes Agent answer. `"store"` stays that `hermes` user.
3. `global-inbox install hermes` sends the `gi` rows to `gi`'s home, as numbers of their own. On a server without that
   user they go to `hermes`'s home, where `gi` only has a guard: it looks at which programs started it.

### The phone's Projects

Hermes has only a week of reports and no closed cards, so it can't work out where a topic stands. The Mac does, and keeps what it got: while the phone is on,
`task-session look` makes one picture per topic and per project, from `core/topics.py`, the same as `projects-at-a-glance`.

- **The pictures are not in the record**. The newest of each is in `phone-pictures.json` beside it (`core/snapshots.py`), which may be thrown away: the next look makes it again.
  A sync sends Hermes only the pictures that changed, into the same file in its copy of this Mac's record. **Below, "a `view` line" means one picture.**
  With one side an older number they are `view` lines in the record, as before; a new Mac finds that out at its first sync with an older Hermes. The first look after
  Hermes said it knows the file takes the words out of the record's last pictures, so an undo never shows what was taken back or turned private since: until the Mac
  has looked and synced, the page has no projects or topics. Undo with the Mac awake, then that is a minute.
- **The old picture lines** leave the record by `gi old-pictures`: all but the newest of each, every line keeping its number. The record as it was stays beside it, and `gi old-pictures --back FILE` puts them back. Both refuse while a worker or a look runs: one from an older number would give a number twice.

- **Privacy is decided there, before the line is written,** whoever runs it: a private topic is only `private`, its state and its place, with no name, project, steps or
  sessions; a private session is "a private session" without its role; private words in a line, a step or a card's gist are covered. A private card isn't listed (the page has
  it from its own line). A private session on no topic is listed under "Private", so it tells no project.
  If the lines can't be written, the front desk gets a report, once a day. `tests/test_phone_projects.py` holds it on Hermes's copy.
- **A topic has its page too**: `about`, `description`, the ids of the tasks it made, and `page`: what is next and what it waits for, when it
  was looked at, how much is new, and the newest 20 (`PHONE_LAST`) of its answers with their questions, of what came out, and of what was written there with
  the replies; of the older ones their number. Private words in it read "(private: read it on the Mac)". A plan that waits without a card is only `wait`.
  The `said` lines of what is written in a topic still don't go. `do`: the buttons it has now.
- **A project's line** has `box` if its note is active or warm: something may be written on it there. `quick`: its quick questions with the replies, private words covered; `of` says which talk a line is of (the newest 20 talks, `older_quick` the rest). The presses `more` and `make` go by it (road 6).
- **A note of a topic is a `view` line of its own** (`of`: `note:TOPIC:NAME`), so it is written only when its words change. It goes if the Mac's page opens
  it too: under `areas/` or `resources/`, never `private/`. Of one that names a private note only the name goes. Over 20,000 characters the rest is "on the Mac".
- **A full number or a password** is cut out of all of it where it is made, and looked for again when sent.
- **What was sent stays in the hub's copy** until the next switch moves it to `old/`; [the page shows none of it](#words-that-turned-private-later) once it turned private here.
- **Opening a topic there is a press** (`seen`), as a look alone changes nothing. It shows at once; the Mac takes it in as a look made then.
- **The road changes the ids** (the topic's or project's `of`, a note's topic, the card ids in `what`). Of the lines from before the switch only the newest of each thing goes.
- **A look that can't read the vault takes nothing away.** macOS keeps the minute's timer out, and to it there are no notes. Then a topic's notes stay as last written, and the projects'
  names are those of the last look that could (`phone-projects.json`).
- **A line is written only on a change.** How long a session has sat idle isn't in it: `since` is, and the page counts from it to when the Mac was last heard.
- **With the Mac shut** the page shows the last picture. `core/feed.py` puts the lines together and orders them with `topics.arrange`, the Mac's own order.

### The phone's page

`gi page` on Hermes is at `https://NAME:8444`, under two words. **Projects** (its number: what needs the person) opens on "All projects" and a line for
each project by where it stands, then "Private", then what has no project by its area. The lines are `core/one_view.py`'s, the Mac's own, over
what the page has (`feed.first_level`); the page only draws them. A card's link (the address with its name after `#`) opens that card, or says
that it is answered (with the answer), put off, closed or not here, with its topic as a link. The page makes a hash of the name (`called` in `core/road.py`, the first 16 of its SHA-256) and asks `GET /card/HASH` (`feed.linked`); a card that isn't private carries that hash, and
never its name. A private card is "not here". The topic of an answered one comes from the pictures, so one older than its topic's newest 20 answers has none. From a Mac or a `gi page` of before there is no such hash or address: then "All projects" opens with the cards
of the project the name starts with all shown, and a name it knows no waiting card for changes nothing. Messages and the search have what was written on topics (the newest 20 of each) and projects (the newest 10) as well (`feed.written`); a press opens it there. **Mail** (`core/page.mail.js`) is Overview's Mail: `gi page` reads the list, the rules and the senders from Hermes's dashboard only when the page shows them
(`GET /mail`, `adapters/mail_dashboard.py`) and sends each button there (`POST /mail`); nothing of it goes into the record or a file, and only the number of lines is kept, in memory.
Send feedback alone goes by the record, as words on the Messages box: "mail ID ID | words" (road 14), and the Mac reads the email itself (`discuss`). **All projects** has [the views](#views) of this phone on top, with Filter under them (below). With none pressed it has an answer that wasn't used, what waits for the person by
project, under "Due" the tasks that are only due (a subtask isn't only due), one line if they are more than three, then one line each for all other tasks, the finished work of the last week, what was pressed and hasn't reached the Mac ("On its way") and what is put off. A card that waits for a reply, and what was answered, are talks in Messages.
A project folds [by state](screens.md), as on the Mac: which states are open comes from the Mac with each project (`open`), and what a topic waits for with the topic (`waiting`). From an older Mac neither comes, and then every state is open. The words of a folded line and the groups of what waits are
`core/view.js`'s, for both screens. A topic whose question stands there isn't listed beside it; the opened question has the way to it. What is unfolded is kept on the phone (`gi-folds`). A line opens to its cards, tasks and topics, a topic to its page, in the order [the Mac has](screens.md), its sessions in words only. "Next new" in
the bar on top goes to the next topic with something new. At the bottom of a topic is its box, with the Mac's buttons but Go to session, Change an answer and Make it a topic; under a project's name the box with Ask, Add as a task, New topic and When there is room
([how they are taken in](#pressed-on-a-topic-or-a-project)). **A question, plan, report or message has a page of its own:** nothing unfolds inside a list. Each is one level: the bar at the top and
the phone's button go up one, to where the list was left, and an answer goes up by itself. From 700 px wide the lines are at the left and the open level at the
right, at first the card that is most pressing. **Messages** has the box at the top, under it the chat with the agent, newest first, and under that what was said. It has a search over what it holds, projects and topics too,
and a sort link. An answer given there to one of `gi`'s own questions is the person's own
(`relayed: false`, `via: "hermes, phone"`): it approves, and "Close it" ticks the task in Todoist. `gi answer` can't say it is the phone.

- **Only what changed is sent.** The page asks every 20 seconds, saying which list it has (`X-Gi-Have`, the `X-Gi-Tag` it got with it). The same list
  is `204` and nothing; else only what changed (`core/delta.py`, put together by `core/delta.js`), and all of it to a phone it doesn't remember, as
  after a restart. The page keeps digests of what it sent, never words. Whatever is over 1000 bytes is sent packed.
- **The tasks** don't come from the Mac. `adapters/tasks_dashboard.py` asks the dashboard on the same server for `what-now.py board`, and
  lets through only what it names: id, title, the project label, area, column, place, minutes, priority, due, deadline, subtask, recurring, put off until,
  of a family request who asked, and `session`: that one is on it, never which, and not of a task that names something under `private/`. A title that `core/unsaved.py` takes for a password or account number isn't sent. They are kept in memory only, never
  in the record or a file. `/waiting` gives what was read last and starts a new reading if that is older than a minute; after a failed one the page says
  how old the list is. The other tasks have what is in progress first, then the rest by rank, fifty at a time.
  A task opens in its place, with its buttons (below). The number is the Mac's (`one_view.for_you`, which `task-session cards` uses too):
  cards that need an answer, plus tasks of To do and In progress that are due or are a subtask and aren't put off. A task an agent has an open question
  on is left to the question, unless it is a subtask.
- **The views** are drawn by `core/page.views.js`, which turns what the page has into the things of `core/view.js`, the rules the Mac goes by too; `tests/test_phone_views.mjs` holds the two screens against each other
  by id, in every shape. `POST /view` (`{name, fields, rename, place, new, remove}`) changes the list on Hermes with the code of `gi view`, behind the page's lock, so it works with the Mac shut. What is pressed or picked is
  kept on the phone only. Whatever is pressed, an answer nobody took is on top; what is due and doesn't fit the place or the time stays on top; and while a filter isn't kept, what waits and isn't in it is
  one line. Of a private card or topic the page knows only that it is there: it is in no view by project or area, and where a view can't tell, it says how many may belong. If the tasks were read before today, what became due since counts as due. Only the Mac has: a
  session stopped at a question in its own window, `gi`'s own tasks, priority and labels.
- **A task's buttons** work with the Mac shut: which it has is [the table's](screens.md) (`core/buttons.py`), less what needs the Mac:
  Done, I'm on it or Not on it, Put off, Bring it back, and under More "Move to backlog", "Wait until", "Date", "Place" and the link to Todoist. A family request has Do it, Not now, Done and Can't instead. **What holds is three things:** the page's lock, a fixed
  list of words (`one_view.buttons`: which of them a task has), and the ids of the list read last. `POST /task` takes
  `{id, do, value, press}`; the adapter refuses another id, a word the task doesn't have and a value that doesn't fit, asks the dashboard
  (`/api/tasks/…`, `/api/request`), and reads the list anew before it replies. `todoist-ops.py` looks at the task again where the list could be out of date:
  no backlog for one with a date or in progress, no other date for a recurring one. **Done** waits 4 seconds for Undo, and goes at once if the page is left. The box at the left of a line is the same Done.
  A press keeps its name until it has a reply, so sent twice it is done once; Done on a recurring task also says which date was seen, and closes only that
  one. Nothing can be deleted.
- **A question or plan has Put off** too, sent as a press like an answer. It shows under "Put off" at once, and there its one button is Bring it back. A private card and `gi`'s own questions have none.
- **The Mac's cards and messages** are on it while [the road](#the-road-to-the-phone) is on. `core/feed.py` reads them from Hermes's copy, with `core/cards.py`
  and `core/said.py`, the same as the Mac. It decides nothing about privacy: a copy has only what the road let go.
- **A press on one is one line in Hermes's record** (`press`: `id`, `at`, `card`, `do`, `text`), which [the Mac takes in](#what-was-pressed-there). The page says
  it is waiting until the Mac's `taken` comes. One that wasn't used shows for a day, with the reason. A second answer to a card that has one waiting is refused;
  Ask and Put off may be pressed again, but the same words are saved once while they wait. Words with a full number or a password are refused before anything is written.
- **What was pressed on a topic or project** (`POST /topic`, `{id, do, words, press}`) shows there until the Mac's picture has what came of it: "Saved. The Mac takes it within a minute.", or with no word
  from the Mac for three minutes "Kept. The Mac is asleep; this goes out when it wakes.", or if the Mac is heard but took nothing for three minutes "Kept. The Mac takes it once Overview is open there."; "On its way…" once a machine has claimed it, whichever it is; or for a day why it wasn't used. While something is on its
  way the page looks every five seconds. Add as a task goes the way of the box on Messages, so it works with the Mac shut, and its reply comes there.
- **A plan's text is fetched when its page is opened** (`/plan/ID`). A plan whose text wasn't kept, as it names a private note, has no Approve: "Read this one on the Mac."
- **The box on Messages says "Message agent".** Its words go through `adapters/capture_dashboard.py`, the one file that knows who gets them (Hermes) and its name:
  `add` posts them to the dashboard's add box on the same server with `from: page`, so the task is labelled `via-page`; `sent` asks
  `GET /api/capture?id=` what became of each and words the reply. The words and ids are in `sent.json` in `gi`'s state (mode 600, 7 days, 20 at most, never
  in the record); the replies are in memory only, and older words leave the
  file at the service's start and hourly, never on a GET. A closed task reads "Done", a question without an answer after 15 minutes says so with the link. `/sent` takes nothing from the phone. Another receiver is another file with those two calls.
- **A question there needs no word in front:** `capture-fast.py` asks Jev two questions more for `via-page` (does it ask to be told something, does it also need something
  done), and hands what only asks to `answer-question.py`: an answered one is closed, so one that holds a task too must not be. The drain does the same with `capture-fast.py --answer ID`. By voice or the dashboard, only "question" or "?" makes one. On the
  page "question" or "work" without a colon is an ordinary word. `--answer` takes only a task that still has `capture` and is open. An answer may draw on Todoist and
  the vault, so it can name other tasks; the prompt forbids `private/`. The answering run names its model itself, an Anthropic one (`MODEL` in `answer-question.py`), as it reads notes and tasks.
- **After a change to the page** run `node --test tests/page_check.mjs`: a real headless Chrome on made-up cards. An install doesn't run it.
- **All words go in as text.** A plan's and a report's headings, tables and lists are built from the text, element by element; a link shows its words and, in grey, its address.
- **A web address can be tapped** (`address` in `page.js`), in a question's, plan's or report's text, and opens in a new tab. It is data from a session: only
  `https`, none with a name before an `@`, never under other words, and shown as the browser reads it (a look-alike letter shows as `xn--…`). Not inside a code block.
- **A reply that doesn't come is given up after 15 seconds**, and the page says so.
- **A choice or Approve waits while there are words in the card's box** ("send it, or clear it first"), as they would go with the card.
- **Words being typed stay** when a new list comes in, also if their card closed meanwhile. They are not kept if the page is reloaded.
- **Finished work has no "Looks right"** there: nothing in the record says that a report was checked.

#### A plan the page can mark part by part

The Mac's Overview tab marks it the same way: both read it with `core/plan.js` ([screens.md](screens.md)). A change there goes live on each with
that machine's install.

A plan's note written like this gets OK, Change or Ask on each part and a button for each choice. All OK sends `Approved`; any Change or Ask sends one
`Change: part 2, change: …`. A note without `## Parts` is shown whole, with Approve, Change and Ask.

```markdown
## Parts

### One plain line for the first part
Its text: paragraphs, lists, tables.

### One plain line for the second
…

## Choices

### A question for the person?
- The recommended answer
- The other one
```

The rest of the note is under "Read the rest of the plan". A choice needs two answers or more. The plan is shown whole, too, if anything under `## Parts` or `## Choices` would not be drawn (words before the first `###`,
a line under a question that is no `-` answer, a second such heading) or if `(recommended)` stands on another answer than the first.

- **Off until `tools/gi-page` is run as root, once** (its first lines say how; `tools/gi-page-undo` takes it back). `install hermes` alone only
  puts the files there. After that an install that changes `gi` restarts the page by itself.
- Its settings are `~/.config/gi/page.json` in `gi`'s home on Hermes, not in this repo: `address`; `phones`, the one device's Tailscale addresses; and
  `dashboard`, the port the dashboard listens on on that server, without which the page doesn't start.
  A phone that joined Tailscale anew has new ones: change the file, then run `tools/gi-page` again.
- **The lock** is `Lock` in `core/page.py`. The page has no port, only a socket file in `/run/user/UID`, which `gi` and root alone can open. Tailscale
  connects there and writes the caller's address into `X-Forwarded-For` itself. An answer also needs our own `Origin` and a header no other page can add.
- For a socket file Tailscale sends `Host: localhost`; the real name is in `X-Forwarded-Host`, so that is what is checked.
- This was read in the code of Tailscale 1.98.4, and `gi-page` refuses another version. After an update of Tailscale read `ipn/ipnlocal/serve.go`
  (`addProxyForwardedHeaders`) and `ipn/ipnauth/ipnauth.go` (`IsReadonlyConn`) again, then change `READ` in the script.
- Never `tailscale funnel` for it, and no `tailscale set --operator`: an operator may move the address.
- Every app on the phone counts as the phone. A private task shows only that it is there.

## The push that opens the page

"1 question waits" on the phone; a tap opens the page. No words of any question.

- **When:** a card that can be answered on the page has waited 5 minutes and the Mac hasn't been touched for 5. One push covers all that wait, and a card is pushed
  for once. A new one brings a push with the number of all, but one push a day at most, and none after 21:00. Cards put off and cards waiting for a session's reply don't count.
- **Private cards don't count either,** as they can't be answered there. When only those wait, no push says so: the page shows them, and the Mac.
- **Two a day,** with the other nudges (`alertlib.nudge`). Before 08:00 or over the two, nothing is queued or held: a later look sends it if it still waits.
  A push that failed is tried again after an hour, not at every look, as it may have arrived.
- **The Mac** says with each sync how many seconds since its last key or mouse move (`idle`, from `ioreg`), only while the phone is on. Hermes keeps the time of that
  touch in `heard.json`. A Mac that is shut or asleep says nothing, so it counts as left. So does one whose sync fails for 5 minutes, also with someone at it.
  One that syncs without saying it (an older `gi`, after an undo) isn't known to be left: no push.
- **The page service** writes `/tmp/gi-waits.json` each minute (the setting `waits` in `gi`'s `settings.json` there): the address, `[id, since, put off until]` per card,
  and that time. It is in `/tmp` because `gi`'s folders are closed to `hermes`, who sends the pushes. The check reads only a list `gi` wrote in the last 10 minutes,
  so with the page off no push is sent.
- **The check** is the alert module `phone-waiting`, every 5 minutes. It makes no task. **To turn it off,** switch off "Something waits for your answer" on the
  dashboard's Alerts page. The class picked there changes nothing.

## Before an undo

Before undoing Hermes to a number without the page (21 and older there, 3 and older for `gi`), run `tools/gi-page-undo`, or its address stays and says 502.


mac-66 and older don't know the refusals above. Before undoing that far, `gi close` the tasks still in the queue.
