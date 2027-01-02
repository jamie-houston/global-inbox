# Installing, checking and undoing

`bin/global-inbox` does all of this. Its header lists the commands.

## The Mac

`global-inbox install mac`:

1. refuses if anything is uncommitted or untracked;
2. waits for any other install, then runs every `tests/test_*` file on a copy of the commit, locked, in throwaway home folders
   ([testing.md](testing.md#running-tests)), in its turn (one whole test run at a time on this Mac, an install first). Exactly these
   files passed a whole run in the last 24 hours: it says which one and skips this step, and waits for no run;
3. tries the new copy on a copy of today's data (the rehearsal, below), and the fences round agents and tests for real ([`gi fences`](agents.md#trying-the-fences));
4. copies the commit to `~/.local/share/global-inbox/versions/N/`, read-only, and tags it `mac-N`. Each number's `.saved/commit.json`
   keeps its commit and a sum of each file, so `check` and `undo` also work in a repo that was started anew and has neither;
5. points the live paths at it, asks Herdr whether a panel broke, and runs `check`.

The installed command hands over to `bin/global-inbox` of the commit, once nothing is uncommitted, so a panel or command that the commit adds goes live with it.
If a commit comes in while it waits, it begins again with that one. A commit whose installer doesn't run stops there and changes nothing: mend it, commit, and install again.
In a script use `global-inbox install hermes mac` (or `mac hermes`): it stops at the first that refuses, exit code 1, and the last line says which one and what was done. Two commands one after
the other go on after a refusal unless each exit code is read.

The same commit keeps its number if you install it again. The live paths (`LINKS` in the tool) are the commands in
`~/.local/bin`, the skills in `~/.claude/skills`, and the panels in `~/.config/herdr-app/mods`. The first two are
links. A panel is a real folder of copies, for the reason in [screens.md](screens.md#how-herdr-loads-a-panel).

### When a fence stops it

`install mac` prints which fence and which try, and nothing was switched. Run `gi fences` from the repo to see it again.

- **"doesn't show this Python which ports other programs have":** macOS shows some Pythons (Homebrew's, on macOS 27) no other program's ports, and gives no error, so
  the fence that shuts them can't be made. Put `/usr/bin` before Homebrew in your `PATH` and start again from a terminal. Starting Apple's Python from
  Homebrew's doesn't help. `gi fences` names the Python it ran under.
- **"got through":** a rule is gone or no longer holds. Mend it in `adapters/`; until then start no agent.
- **"the try itself doesn't work" or "stopped by something else":** most likely macOS changed what is tried, not the fence. Mend the try in `adapters/fence_tries.py`, or the name in `SERVICES` in `adapters/fences.py`.
- **An install that can't wait:** take the line `try_fences(new)` out of `install_in_turn` in `bin/global-inbox`, commit, run `./bin/global-inbox install mac` from the repo, and put it back after. No agent
  should run meanwhile. This is the user's choice, not a session's.
- **If `sandbox-exec` itself is gone,** every test fails too, as they run in it, so no number can be installed until the lock has another way. `global-inbox undo mac` doesn't use it and still works.

### The rehearsal

Before anything is switched, the new copy's reading commands (`board`, `questions`, `projects`, `cards`, `topics`,
`projects-at-a-glance`, `messages`, `mail`, `asked`, and `gi status|queue|questions|messages`) run on a copy of today's data, and what they
give is held against the new copy's `shapes/`, as `state.json` is (`tools/rehearse.py`).

- The copy is a made-up home in `~/.local/state/global-inbox/rehearsal`: both state folders, the notes under `areas/`, `resources/` and
  `_hermes/` (never a folder called `private`), Claude's session files and transcripts (not those of a project folder with `private` in its
  name), and what `hc` and Hermes answer now (both only read; without Hermes, the task list read last).
- The commands run there under the practice lock: they can write nowhere else and reach nothing off the Mac.
- A mismatch, or a command that fails in the new copy and not in the live one, stops the install with nothing changed. Only field names
  that the code itself writes are printed; a name that may be data says `(a name of its own)`. To see more, run the command from the repo.
- The folder is removed afterwards, also after Ctrl-C or `kill`, once or twice. What a `kill -9` leaves, the next install removes first.
  The guard on private notes keeps sessions out of it.
- With settings missing (a new Mac) it is skipped, and says so.

`global-inbox undo mac` goes back to the number that was live before this one, and `versions` lists them all. What
an older number never had (a skill, a panel, `gi`) is taken out, or goes back to what was in its place. Data is left
alone; `task-session`'s `state.json` from before each install is kept in `versions/N/.saved/`. Don't put back one from before what was said moved
into the record (it has no `said_moved`): its threads would be taken in a second time.

**What was said** is in [`gi`'s record](agents.md#what-was-said), which older numbers don't read. So `undo` to one of those first runs
`task-session back said`, which writes their files again; if that fails, nothing changes. The next `install mac` takes in what was said meanwhile.
**Questions and plans** are there too, from `core/cards.py` on: `undo` to a number without it runs `task-session back cards`, which writes the open ones,
and the answers nobody took, into the inbox notes again (a private card's words too, as they were there before). `back cards` runs first; if either fails, nothing changes.
**Answers held for a task's session** are only there from `core/answers.py` on: `undo` to a number without it first runs `task-session back held`, which writes them into
`state.json`. While `held.back` is there no answer is saved, as the older number would never hand it over; `check` says BROKEN if the live number has `core/answers.py`.
If `undo` breaks off after that, with the newer number still live, it takes `cards.back` (and `held.back`) away again and says so. With the older number live already, only `install mac` puts it right: another `undo` goes one number further back. `check` says BROKEN when that file is there and the live number has `core/cards.py`.
**Before undoing to a number without `core/road.py`** (the phone's cards): `gi phone off`, then `global-inbox timer off`, as the older number doesn't know the timer
that runs every minute; then `undo hermes`, `undo mac`, and `timer on` run from the older number's own copy (`versions/N/bin/global-inbox timer on`), which sets only the two it knows.
The `look` timer stays after an undo and does nothing: an older `task-session` has no `look`, and says so to nobody. `timer off` removes it.
**After an undo to a number without `core/topics.py`, private topics can be read by any session:** `back topics` puts their names and words in
`topics.jsonl`, which the older version shows to all, and a card or report it writes for one carries the name into the record in the open. A note or
plain words it hangs on a private topic stay private at the next `install mac`.
**Install it while no other session writes to topics:** a `done` or `add` that a command of the older version writes while the move runs can be set
aside unread (it stays in `aside/`).
A number whose `gi` has no list of what may go to Hermes (`mac-97` and older) is refused once the record has such lines: it would send the words.

The `global-inbox` command itself stays on the newest copy after an undo, so the newest tool has to understand old
numbers. Numbers up to 72 are from before the repo had `bin/` and `screens/`; `OLD` in the tool says where they keep
each file. Keep that list for as long as those numbers can be undone to.

## Settings

A first install (no record of an earlier one and no settings file) leaves `~/.local/share/overview/walk.json`: Overview then opens its walk-through once,
with the buttons at the left on. It also writes `"front_desk": "desk"` into the new settings file: the front desk is on, and uses nothing until its
button is pressed. Done or Skip all removes the file, and so does `install.sh --remove`. **Show me around** on the Settings screen shows it again.

The Settings screen shows every one of them that counts on this computer, in groups, with what holds now. A choice is there for `local_page`, `tasks` and `at_once`; for
the others it says the line for the file. `task-session setting` says the same in a terminal, and `task-session setting NAME VALUE` changes one of those three,
for you only. Of a server both say only that it is set. [`share/settings.example.json`](../share/settings.example.json) has made-up lines to copy from: never copy the whole of it.

Where things are is in `~/.config/gi/settings.json`, beside what `gi` reads there (`core/settings.py`). Nothing is built in: what is
missing is named where it is used, and `global-inbox check` lists it. It isn't in git, so copy it aside before changing it. No secrets in it.
A Mac with no server names none of the last three below, nor a `hub` or `store`: then nothing is asked of one ([screens.md](screens.md)).

```json
"vault": "~/notes",
"repos_folder": "~/src",
"server": {"hosts": ["USER@HOME-ADDRESS", "USER@AWAY-ADDRESS"], "scripts": "/home/hermes/.hermes/scripts"},
"dashboard": "https://SERVER-NAME:8443",
"page": "https://SERVER-NAME:8444"
```

- The second host may be left out.
- `me`: the owner's name, as it stands in the record. With a capital it is what messages call them; without it they say "the user".
- `machine`, `agent`, `routes`, `repos`, `cleared` and `may_go` are `gi`'s ([agents.md](agents.md)); `waits` is a file that says what waits, for whatever sends your pushes.
- `session_agent`: `"devin"` to start sessions with Devin in place of Claude. `launcher`: the full path of your own program that starts them.
- `repo`: where Overview's own code is kept, for `global-inbox`.
- `sources`: programs that say what is in your lists elsewhere, such as pull requests, for the command `items`; `core/sources.py` has how one is written, and
  `items try NAME` tries it. Without it nothing is asked anywhere. Not on the server.
- `sources/local` is one of them: your own tasks in a file on this computer, for whoever has no task app. The top of that file has the lines for the settings, and
  `items --help` the commands. It needs no `keep`, as its file is on this disk already.
- `sources/github` is another: issues and pull requests, through your own `gh`. An issue can be closed and opened again, on its topic's page or with
  `items done` and `items reopen`; a pull request can't be changed, and nothing there is merged, approved or commented on. `"read_only": true` on the
  source in the settings turns closing and reopening off.
- `"tasks": "local"`: Overview's task list is that file, on a Mac without a server. For this the source needs `"keep": true`, as Overview keeps a copy of the list for when
  it can't be read (readable by you alone; `items forget` takes the task out of it too), and level `personal` or `open`. With a server or a `store` the setting isn't followed, and `task-session board` says so. Way back: take the line out;
  the tasks stay in their file.
- `jobs`: your own launchd jobs for the list of jobs, by launchd's label (its plist is `~/Library/LaunchAgents/LABEL.plist`). Only what is named shows:
  `"jobs": {"com.example.weekly-summary": {"name": "Weekly summary", "what": "What was done this week.", "result": "A note", "run": true}}`.
  `"run": true` gives it **Run now** on this Mac's own screen; `"ai": true` says that it uses AI. With a server, what you write there shows on the phone too, without the button. There is no command in the settings: Run now is
  `launchctl kickstart` of that label, which leaves a run that is going alone. Only you can press it. "Last run" is when the file in the plist's
  `StandardOutPath` was last written, so write there only on a real run. A job of launchd may not read Documents and other guarded folders, though
  a run by hand can: try it through launchd.
  `"change": true` gives it **Turn off**, **Turn on** and **Change** (how often). It is for a plist that is a plain file of yours, not a link, with a time
  (`StartInterval` or `StartCalendarInterval`) and no `KeepAlive`; only that time is written, and the time from before is kept, so **Back to how it came** puts it
  back. A binary plist stays binary; comments in an XML one are lost when it is written. Off is `launchctl disable`, so it holds after a new login; it doesn't stop
  a run that is going, and while one is, nothing is changed. What you chose is in `~/.local/state/gi/jobs.json`.
- `shared`: repos with jobs that somebody shares, a name and an address for each: `"shared": {"team": "https://example.com/team/jobs.git"}`. A Mac only; without it
  nothing is read. A job is a folder `shared/NAME/` of such a repo, with its program (`.py` or `.sh`) and a `job.json` ([an example](../shapes/shared-job.json)).
  Your own git access reads it. On the screen it is all in Jobs ([how](screens.md)). In the terminal: `gi shared list` says what is there and `gi shared show team/NAME`
  shows all of one before anything of it runs; that ends with the line that adds it. It is added switched off; `gi shared on NAME` gives it its time, `off` takes that
  away, `remove` takes it off (its results stay in `~/.local/share/global-inbox/shared-jobs/NAME`). `changes NAME` says what a newer version changes, `update NAME`
  takes it, `leave NAME` keeps yours. Adding, switching on, updating, taking off and opening a session on one are yours to do, not an AI session's.
  One of your own that `jobs` names goes the other way with `gi shared mine LABEL`: what would go and what stops it. `copy LABEL` opens a session that makes it, `words --word WORD` fills
  your list of words that never go, and `send` is the line that `mine` ends with, yours only ([how](screens.md)).
  **A run is fenced by macOS:** it reads and writes what its page says and no more, never your private notes, keys or the keychain. Internet is off unless the job
  says it needs it; then it reaches any address, your home network too, but not this Mac's own ports. A job that may read `~/.claude/projects` reads what was said in
  your Claude sessions, not only the counts. Jobs that use AI can't be added yet. It makes no links, writes no file that gives an AI
  session orders (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, hidden ones), and what it leaves running is ended with the run. A fence is no proof that a program is
  harmless: read it.
  **What a job has to be:** at most 40 files and 200 kB, 500 letters to a line, no letters that don't show, and no two names that a Mac takes for one; a repo has at most
  60 jobs. Its `reads` name no hidden folder, Library, other home, other disk or temp folder; only `~/.claude/projects` is excepted. What breaks one of these is listed with the reason, and can't be added.
- `project_folders`: a list of folders in `vault` where projects and plans are looked for, in place of `areas/` and `resources/`. Only for a Mac without a server:
  the server's scripts, `route` and the check of the inbox notes look in `areas/` whatever it says. One that can't be used stops every command that needs it.
- A project's code is the repo in `repos_folder` with the name of its note's folder, or the folder there that a line `repo: NAME` in the note names.
- `local_page`: `true` for the page in this Mac's own browsers. Only on a Mac without a server ([screens.md](screens.md#the-page-in-this-macs-own-browsers) has how it is kept shut,
  and how to try it). Without it, or with a server, nothing listens.
- `at_once`: how many sessions may work at once before a Start waits for its turn, a number from 1 to 9; without it 2. Only on a Mac without a server
  ([how](sessions.md#start-waits-its-turn)). Two that change the same code never work side by side, whatever it says; with 9 only that rule is left.
- `news`: a file of Overview's repo that a job looks at for you, with a name for each look: `{"for-work": {"file": "for-work.md"}}`. A plain file of the
  repo is the one kind there is; nothing in it is ever run. Only on a Mac without a server; run `sh install.sh` again after adding it. Every ten minutes the
  job fetches `main` (nothing is pulled) and, where the file has changed since its first look, files one card with the two versions' ids. **Yes** starts one
  session that reads the difference and tells you what is asked of this computer ([its brief](../share/news-brief.md)); **Not now** is quiet until
  something newer comes. Without the setting there is no such job.
- `project_servers`: `{"LABEL": "NAME"}`. A session started for that project also gets your MCP server NAME (one you added for yourself, `~/.claude.json`): a lane leaves
  your own settings out, and its servers didn't come with it. The server's address goes into a file only you can read. A run
  that only reads, or that nobody watches (`unattended`), doesn't get it.
- `front_desk`: a session that you talk to about what to work on. Only for a Mac without a server. `"desk"` switches it on, as **Settings** does with a
  press; another text is what it is called, and counts as on. Overview then has a **Front desk** button, which opens one on your own Claude plan. What
  takes work is typed to the Claude session whose terminal has the label `role=boss` (the button's has it), and "Send to the front desk" works
  ([how](sessions.md)). Way back: Off in Settings, or take the line out.
- **How your front desk talks** is no setting but one file beside this one, `personality.md`; with none it is Dry. `task-session personality` shows the
  four ready ones (Plain, Warm, Dry, Short), `task-session personality plain` picks one, and you can put your own words in the file. Picking keeps a
  text of yours beside it. It counts from the desk's next start. Way back: remove the file.
- `unusual_weeks`, for `cost-facts`: `"FROM..TO"` (two days, YYYY-MM-DD) for weeks that are never a yardstick, or `"none"`.
- `page_title`, on the server only: what the browser calls the phone's page.
- `ask`: the one person outside who may be asked, `{"name", "from", "note", "page"}` ([what it does](ask.md#asking-and-answers)). Without it, or without `hub`, nobody can be.
- The guard on private notes always protects the folder that the owner's values name; `vault` can only add one. `tools/at_home.py` reads the values
  from `~/.local/share/global-inbox/at-home.json`, and `install mac` copies them into each numbered copy, so a change counts from the next install;
  one that differs from the live copy's needs `--new-values`. That file is never shared. On a Mac
  that never had it (no such file, no word list and no installed number) nothing is private and nothing is guarded, unless the settings have `"private": true`: then it is the folder `private` in `vault`. Any other
  value counts as true, and with settings that can't be read the guard refuses every call.
  On a Mac that had it, values that are missing or wrong are damage, and so is `tools/at_home.py`
  gone from the whole repo: every call is blocked until that is put right.
- The skills can't read settings: they say `ssh hermes`, so `~/.ssh/config` needs a `Host hermes`, on the Mac and on the server.

**On the server** they are in `~/.hermes/state/private.json`, read by `hermes/private_settings.py`. A script that needs one that is missing
stops with its name before it does anything; the alert runner reports it as a broken check, and the nightly system check names each one. Fill it
before an install; older numbers ignore keys they don't know. No secrets are added by these.
`alerts` holds one entry per alert, by its id; change one with `private_settings.py alert ID FILE`, which checks it first.

```json
"timezone": "AREA/CITY",
"todoist_areas": {"home": "ID", "work": "ID", "personal": "ID", "family": "ID", "financial": "ID"},
"todoist_backlog_sections": {"home": "ID", "work": "ID", "personal": "ID", "family": "ID", "financial": "ID"},
"dashboard_url": "https://SERVER-NAME:8443",
"home_assistant_url": "http://HOUSE-ADDRESS:PORT",
"family_lists": {"todo.LIST": "NAME"},
"me": "NAME",
"proxmox_url": "WHERE-IT-ANSWERS",
"vault_name": "NAME",
"projects_folder": "FOLDER/OF/THE/PROJECT/NOTES",
"pile_day": "YYYY-MM-DD",
"cost_compare_from": "YYYY-MM-DD",
"sheet_id": "ID",
"employer": "WORD",
"quiet_copies_of": ["ADDRESS-START"],
"first_labels": ["MAIL-LABEL"],
"calendar_home_words": ["WORDS IN A TITLE"],
"last_labels": ["TASK-LABEL"]
```

The last four may be empty lists: whose account copies are only logged, the mail labels offered first, the words in an event's
title that mean it is at home, and the task labels that name a task's project only when no other does.

### After an update: new settings, and changed defaults

Every setting is listed in `core/settings_list.py`, and a test fails when the code reads one that the list lacks. An update that brings a new setting, or a new
built-in default, says so on Overview's top line (**Choose**, or **Put off**) and on top of Settings under "New since your update", until it is chosen. Until then the
default holds. A setting that is in your file is yours: it isn't changed, and not asked about.

The screen writes only `local_page`, `tasks` and `at_once`, as one line more in your file; the rest of it stays letter for letter. A name that is in it is never written over, a file that
doesn't read (one with comments, say) or is read-only is not written, and an AI session is refused. The rest is shown with the line to add, and **Got it**. That is a guard against slips, not a lock: whoever runs as you can edit the file. What was seen (names
and built-in defaults, no value of yours) is in `~/.local/share/overview/settings-seen.json`; without it the next look asks nothing.

## The guard on private notes

**If the guard stops everything:** `rm ~/.local/bin/private-guard`, in a terminal of your own. That frees every session at once, also those from
`launch`. `global-inbox install mac` puts it back. The likeliest cause is a `python3` that doesn't start (after a macOS update, say).

`bin/private-guard` keeps ordinary sessions out of the vault's `private/` ([what it does](sessions.md#private-notes)). `install mac` puts the
program in place; Claude calls it only once these lines are in `~/.claude/settings.json`. They go in **by hand, after the install**, each as one
more item in the list that is there. **All of them, and the next one, in one save**, as sessions typed by hand reread the file at once. Then check
it: `python3 -m json.tool ~/.claude/settings.json > /dev/null`.

```json
{
  "permissions": {
    "deny": ["Read(~/notes/private/**)"]
  },
  "hooks": {
    "PreToolUse": [
      {"hooks": [{"type": "command", "command": "[ -x \"$HOME/.local/bin/private-guard\" ] || { touch \"$HOME/.local/state/task-session/guard-off\"; exit 0; }; exec \"$HOME/.local/bin/private-guard\"", "timeout": 10, "onFailure": "block"}]}
    ],
    "PreSkillShellCommand": [
      {"matcher": "Bash|PowerShell", "hooks": [{"type": "command", "command": "[ -x \"$HOME/.local/bin/private-guard\" ] || { touch \"$HOME/.local/state/task-session/guard-off\"; exit 0; }; exec \"$HOME/.local/bin/private-guard\"", "timeout": 10, "onFailure": "block"}]}
    ],
    "PostToolUse": [
      {"hooks": [{"type": "command", "command": "[ -x \"$HOME/.local/bin/private-guard\" ] || { touch \"$HOME/.local/state/task-session/guard-off\"; exit 0; }; exec \"$HOME/.local/bin/private-guard\"", "timeout": 10}]}
    ],
    "PostToolUseFailure": [
      {"hooks": [{"type": "command", "command": "[ -x \"$HOME/.local/bin/private-guard\" ] || { touch \"$HOME/.local/state/task-session/guard-off\"; exit 0; }; exec \"$HOME/.local/bin/private-guard\"", "timeout": 10}]}
    ]
  }
}
```

And the line there that calls `session-start-hook` gets `--guard` after the program's name, so a session's record says it was guarded:

```
[ -x "$HOME/.local/bin/session-start-hook" ] && "$HOME/.local/bin/session-start-hook" --guard || true
```

- A session typed by hand rereads the settings at once, also while it runs. One from `launch` has its own copy and keeps what it started with.
- `"onFailure": "block"`: a guard that crashes, or takes over 10 seconds, blocks the call. Without it Claude lets the call through.
- The first half of the line lets every call through when the program isn't there, so `undo mac` can't stop the sessions. It also sets the time
  of `guard-off` in `task-session`'s state folder: a session that started before that time ran unguarded for a while.

**To take it off for good:** the lines above out of the settings (and `--guard`), in one save; `touch ~/.local/state/task-session/guard-off`; then
`global-inbox undo mac`.

## Hermes

`global-inbox install hermes` joins the committed `hermes/` folder with the
`hermes/` folder of this project's folder in the vault (rules, prompts, server skills). It runs `tests/hermes/` on the
joined copy and `tests/test_homes.py`, `tests/test_shapes.py` and `tests/test_seams.py` on the whole commit, then sends the files as one number and makes it live. The
commit is tagged `hermes-N`.

`hermes/targets` is the one list of what goes where. Rows starting `../` come from the top of this repo: the parts of
`gi` the server needs (they go to the user `gi` once there [is one](agents.md#a-user-of-its-own-there)). The skills `now`, `project` and `token-audit` go along, whole.

**The private part is in the vault**, in that folder: the rules and prompts, and the code about
money and the house, and `backup.list`, which `hermes-backup.sh` reads. `targets.home` there lists those files (same form), `jobs.about.home.json` has the words of their jobs, one a line,
which go after the last job of the same group, and `tests/` their tests, which the install runs beside `tests/hermes/`. The install stops,
with nothing changed, if a list or a listed file is missing, if a line can't be read, if code there is in no list, or if a file is in both
places. A copy of `global-inbox` from before `targets.home` is stopped by `tests/hermes/test_installer.py`: it would take those files off
Hermes. The way back over that point is therefore: undo, revert both commits, `install mac`, and only then `install hermes`.

Job texts go to `~/.hermes/prompts`; the install never changes a job. `deploy-drift` names a job whose text differs from its file and gives the command.

`tools/hermes-apply` is the server's half, there as `~/.hermes/releases/apply`. It stops and shows the difference if a
live file was edited on the server, never overwrites a file it didn't know about, removes on undo only what an install
created, and restarts `task-dashboard` only when a file that service holds in memory changed, and `gi`'s [page for the phone](agents.md#the-phones-page) if that
is on and `gi` changed. It never restarts the Claude services, as that would cut off a running session.

## The check

`global-inbox check` only looks. It compares:

- each file of the live number with its commit, and each live path with the number;
- what `task-session` answers now, and today's `state.json`, with the saved [shapes](testing.md#shapes);
- that nothing said earlier is still waiting outside the record;
- the skills on the Mac and on Hermes with `skills.allow`, in the vault's `hermes/` (the nightly run reads Hermes's synced copy);
- the vault's project notes: each needs a label of its own.

Run by hand or at 03:00, and not as part of an install or undo, it also makes the **nightly comparison**: the two records, the
phone's page against the open cards, a card about a closed task (asked of Todoist by `links.py --closed` on Hermes), and
anything shown twice or missing from Overview. Where something differs it waits two minutes, looks again and keeps only what
is there both times. The finds are notes, never `BROKEN`, as `undo` cures none of them; `--report` leaves them on Hermes as
`compared`, and the alert module `nightly-comparison` (09:55) makes one message of what is new.

At 09:55 that module also runs `links.py --json` on Hermes: a review card whose task is closed, a dated email with no task, a
task whose email was deleted for good, and a task of a project marked done. A link counts only if it was there on an earlier day
too. A review card whose task was closed on both nights is then closed (`handled`; the email isn't touched), with its old
status written to `~/.hermes/state/nightly-comparison.log` on Hermes; the rest go in the same message. If Todoist, Gmail, the
cards or the vault can't be read, the links are "couldn't look": no finds and no card closed, said after seven days in a row.

`BROKEN` lines make it fail and name the undo command. A `note`, or "couldn't look" (Hermes is away, say), does not.
Todoist labels the scripts use but the account lacks are a note, as Todoist makes a label when a task first gets it.

## Timers

`global-inbox timer on` gives the Mac four, through launchd; `timer off` removes them all. A missed run goes when the Mac
wakes.

| Timer | When | Log |
|---|---|---|
| `check --report`, which leaves its result on Hermes | nightly, 03:00 | `~/.local/state/global-inbox-check.log` |
| `cost-facts`, the week's Claude cost | Sunday, 17:00 | `~/.local/state/global-inbox-cost.log` |
| `task-session look`, which [writes down the sessions](sessions.md#what-is-written-about-a-session) | every minute | none |
| `gi sync --only`, which [carries the record](agents.md#the-copy-on-hermes) to Hermes and back | every minute | none: it would grow by a line a minute. `gi status` says when Hermes was last heard from |

On Hermes the alert module `system-check` reads that result and looks at the server's own jobs.

`gi alone on` adds one more, for [lookups that start by themselves](agents.md#lookups-that-start-by-themselves). `timer on` never adds it; `timer off` removes it too.
Before undoing to a number without `gi alone`, type `gi alone off`: the older one can't take the turn, and starts nothing.

macOS keeps a program started by launchd out of a vault in the Documents folder. `gi sync` needs nothing there: it goes by the last good copy of the routes file. The
other two then use Hermes's synced copy over
ssh: the check looks at the project labels there (`tools/vault_labels.py`), and `cost-facts` writes its files there. If
Hermes doesn't answer, the check says "couldn't look" and `cost-facts` stops with nothing written. A check that crashes is
reported as broken. `system-check` shows an "ok" from before the last 03:00 as "NOT RUN since …", never as ok.

## When the tool is broken

- Mac: `sh ~/.local/share/global-inbox/versions/0/restore.sh` puts back the links from before the first install, which
  run from this folder.
- Hermes, in a shell there: `~/.hermes/releases/apply undo`. Number 0 is copies of what was there before the first install.

## Somebody else's Mac

`install.sh`, at the top of the repo, sets the tab up from the repo itself. The [guide](../README.md) is for them, and `your-own-skills.md` says what
their own skills need to work with it. `tests/test_own_skills.py` runs that page's table as it stands, and holds every command a skill names against
`task-session`.

- It puts to use only what `share/list.txt` names. `tests/test_line.py` holds that those files stand by themselves.
- `share/install.py` is what `install.sh` does. It writes down what it made in `~/.local/share/overview/made.json`; `--remove` goes by that alone, and
  what differs from it is never touched. `tests/test_share_install.py` tries it with files in the way, a second run, a moved folder and a run cut off.
- **The look for a newer version** (`adapters/news_mac.py`): where the settings name no server and the folder is a git clone with an `origin`,
  `install.sh` adds one timer, `com.global-inbox.news`, noted in `made.json`. It runs `git fetch` of `main`, asks nothing and changes no file in the
  folder; what it saw, Pause, how often and what is put off are in `~/.local/share/overview/news.json`. Not reached: it tries again after 1 and 5 minutes, as a Mac that just woke
  has no network yet. Anywhere else there is no job and no line.
  `--remove` takes both away.
- **A look for news** (the setting [`news`](#settings)) is in the same program, timer and file, with one fetch for all that are due; with one on, the timer
  fires every ten minutes and the look for a newer version waits for its own time. What it sees goes to `task-session news-look`, which files the card and,
  on a yes, starts the session. A yes is marked as taken before the start, and a version a session was started for starts none again.
- **Update now** (`adapters/update_mac.py`) is a process of its own under `~/.local/share/overview/update.lock`, started only by a person's press. It
  moves the folder by a fast-forward, or back by `git reset --keep`, never over a changed file or one of yours where the version makes a file, and then
  runs `install.sh` with the `PATH` of the terminal that installed it last (`path` in `made.json`). What it is about to do is in `news.json` first.
  A `git` that was killed leaves `.git/index.lock`: the line says what to do, with the command to copy, and only you take the file away.
- It stops on the owner's own Mac: `~/.local/bin/task-session` is there and isn't its own.
- On a Mac without a server `launch` starts Claude with the person's own settings file and no snapshot of it. With the snapshot Claude Code asked at
  every start whether the folder with the skills is trusted.
- Another picture: look at it, then put the print that the word check says into `share/fine.txt`. No check reads a picture; it only stops at what a PNG
  holds besides (a text, a place, bytes after its end). `sips` writes such a part (`eXIf`): take it out.
