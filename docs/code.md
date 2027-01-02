# The code, and how to change it

**What it does, with pictures: [start.md](start.md).** The [guide at the top](../README.md) sets up one tab on a Mac; this page is for the whole of it,
with a server, and for changing the code.

The owner's task system in code. Todoist holds the tasks. This repo is everything around it: the scripts on the
Hermes server that sort mail and captures, the commands on the Mac that hand a task to a
Claude session or an agent, the panels in the Herdr app that show what needs the owner, and the tool that installs all
of it and can undo it.

```
            phone, voice, Gmail
                    |
                    v
   HERMES (server)  hermes/        <---->  Todoist: the tasks
     jobs, alerts, dashboard, the only Todoist key
                    ^
                    | ssh, and the dashboard's web address
                    v
   MAC              bin/task-session       hands a task to a Claude session
                    bin/gi + core/ + adapters/   hands a task to an agent, keeps the queue
                    skills/                what those sessions know how to do
                    screens/               panels in the Herdr app: show it, and run the two commands
```

Nothing on the Mac or on Hermes runs from this folder. `global-inbox install` copies a commit out as a number, and
that number is what runs. Saving a file here changes nothing until then.

## Where things are

| Folder | What is in it |
|---|---|
| `bin/` | the commands, linked from `~/.local/bin`: `global-inbox`, `task-session`, `gi`, `job`, the front desk's command, `cost-facts`, `ask-video`, `items`, and what Claude Code runs itself (two hooks and `private-guard`) |
| `tools/private_rules.py` | what is private in the vault, and what a session may not open; `bin/private-guard` asks it before every tool call |
| `tools/sessions.py` | the sessions themselves: the one file that runs Herdr and `hc` and reads what Claude keeps of them; `task-session` asks it |
| `tools/sessions_devin.py` | what Devin keeps of its sessions, only ever read; only `tools/sessions.py` asks it |
| `core/`, `adapters/` | what `gi` is made of: its rules in `core/`, and one file per outside thing (Claude, Codex, Antigravity, Todoist, ssh) in `adapters/` |
| `commands/` | families of `task-session`'s commands, one file each (`cmd_*.py`); what stays in `bin/task-session` they reach as `ts.`, and it takes back by name what it calls |
| `ask/` | a page where one person answers questions with a link and no login; it stands on its own ([ask.md](ask.md)) |
| `screens/` | the Herdr panels, each folder named as Herdr knows it |
| `skills/` | the Claude skills, linked from `~/.claude/skills` |
| `hermes/` | everything that runs on the server; `hermes/targets` lists which file goes where |
| `shapes/` | saved examples of what one part hands to another; the tests hold both sides to them |
| `tools/` | used by installing and testing: the practice server, the lock, the shape checker, the server's half of an install |
| `tests/` | every test and its helpers; the server's are in `tests/hermes/`. A skill's own test stays with the skill |
| `install.sh`, `share/` | what sets the tab up on somebody else's Mac: the installer, the list of the files it puts to use and their skill |
| `room/` | what `tools/room` puts in the room on the NUC ([room.md](room.md)) |
| `docs/` | [the guide with pictures](start.md), and the detail by topic (below) |

The rules, prompts and server-side skills the owner edits are in the vault, in the
`hermes/` folder beside this project's notes. An install to Hermes joins them with the code.

## Everyday commands

```bash
task-session board          # the task list, as the panels get it
task-session start ID       # give a task to the main Claude session
gi add "TASK" --repo NAME   # put a task in the agents' queue
gi run                      # work the queue
gi questions                # what waits for you; answer with: gi answer N WORDS
global-inbox versions       # which number is live, on the Mac and on Hermes
global-inbox check          # is the live Mac side whole? Only looks
```

`task-session --help`, `gi --help` and `global-inbox` typed alone list the rest.

## Change something

1. Edit here, and run the test for what you changed, locked, away from anything real (all of them: `global-inbox test`):

   ```bash
   global-inbox practice run python3 tests/test_route.py
   global-inbox practice run node --test tests/test_panel.mjs
   ```

2. Commit. An install takes a commit, never loose files.
3. Install. It runs all the tests first and stops, with nothing changed, if one fails.

   ```bash
   global-inbox install mac       # commands, panels, skills
   global-inbox install hermes    # the server's scripts, the vault's rules, and the skills and gi files it uses
   global-inbox install hermes mac   # or both, in the order you type: it stops at the first that refuses
   git push
   ```

`install mac` always runs the install tool of the commit it installs. If you changed the tool, run `./bin/global-inbox install hermes`
from here: there the one on your PATH is the installed one. On a new Mac, `./bin/global-inbox install mac` is the first install.

## Go back

```bash
global-inbox undo mac        # the number that was live before this one
global-inbox undo hermes
```

Undo changes code, never data. If the tool itself is broken, two scripts work without it:
[install.md](install.md#when-the-tool-is-broken).

## More

- [design-rules.md](design-rules.md): what a change has to keep true, and why
- [install.md](install.md): numbers, undo, the check, the nightly timers, Hermes
- [testing.md](testing.md): the lock, the practice server, shapes
- [sessions.md](sessions.md): `task-session`, the front desk, the hooks
- [agents.md](agents.md): `gi`, its agents, tasks from Todoist, the copy on Hermes
- [room.md](room.md): the room on the NUC, for when the Mac is shut
- [screens.md](screens.md): each panel, and how Herdr loads it
