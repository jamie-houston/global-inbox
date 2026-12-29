---
name: wrap-up
description: End a Claude session so nothing is left only in that conversation, then say whether it is safe to close. Use when the owner types /wrap-up, or says "wrap up", "wrap this up", "clean up this session", "can I close this?". Works in any session, project or not. Not for Gmail cleanup or the old-task cleanup.
---

# Wrap up this session

Do the steps in order, then report. A second run must change nothing, so look
before you write: skip whatever is already there.

Never close the tab, mark a task done, answer a question for the owner, or send
anything.

## 0. What is this session?

- **Linked task(s):** `hc get "$HC_TERMINAL_ID" --json` → `labels.todoist`, plus
  any task this session was handed or worked on (its `Task t…` message).
- **Main session?** `state.json` in `${TASK_SESSION_STATE:-~/.local/state/task-session}`:
  yes if its `main` equals `$CLAUDE_CODE_SESSION_ID`. Its `in_main` lists the
  tasks it holds; those are linked tasks too.
- Task details (title, description, `fields["left off"]`, project folder):
  `task-session board`.

## 1. In a project with stories?

If this session worked on one (a vault folder with `stories/README.md`), follow
`~/.claude/skills/project/references/finishing.md`. Then do only what is left of
the steps below.

## 2. Loose ends

Anything decided, found or promised that exists only in this chat goes to its
home, once:

- decided on a project, by the owner or someone else, in this chat too: `task-session decide PROJECT "what counts now" --under HEADING --by WHO --where chat`,
  one line each (a change: add `--instead "part of the old line"`). See first, with `task-session decided PROJECT "its words"`, that it isn't there
- about the linked task: `todoist-ops.py edit <id> --append "…" --via claude`
- anything else about a project or area: its note
- a new to-do: `todoist-ops.py create --backlog --via claude …`

`todoist-ops.py` runs as `ssh hermes python3
.hermes/scripts/todoist-ops.py …`. Nothing goes in `private/`.

## 3. Overtaken questions

`task-session questions`, and look only at this session's own task or project.
Run `task-session settle <key> "<why>"` when the owner settled it here, or a newer
question replaced it or asks the same thing. If unsure, leave it open.

## 4. Left-off line

What was done and the next step, in one line. Skip it if the existing line
already says so.

- Linked task: `task-session leftoff <id> "<line>"`, for each one.
- No task: one dated line in the project or area note's `## Activity log`.
- A story project: step 1 already covered it.

## 5. Commit this session's own files

Only files this session changed. In each repo, read `git diff -- <file>` first:
if it holds lines this session didn't write, leave the file uncommitted and name
it. Otherwise commit by name: `git add -- <new files>`, then
`git commit -m "…" -- <files>`. Never `-A`, `-a` or a bare commit. No push,
unless that project's finishing rules say so.

## 6. Main session only

After step 4 has a left-off line for every task in `in_main`, run
`task-session release`.

## Report

Check what closing would lose:

- helpers still running: your own background agents, and live terminals in
  `hc ls --json` whose `parent` is `$HC_TERMINAL_ID` (closing kills them)
- a command still running in the background
- files left uncommitted
- a question still waiting for the owner

If none, the first line is **Safe to close.** Otherwise it is **Not safe to
close yet:** and the list, each named. Don't stop or kill anything to make the
list shorter. Then what was closed and saved, one line each.
