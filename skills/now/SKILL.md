---
name: now
description: Give the owner a short task list that fits the time and device they have, drawn from live Todoist (backlog tasks included), and mark items done. Use when the owner types /now, or asks "what now", "what can I do in 20 minutes", "I have an hour on my laptop", "give me something to do from my phone"; and when, after such a list, they say "done 1 3" or "finished 2"; and when they say "continue <task>" or "pause <task>" to go back to or set aside a task's Claude session.
---

# /now — what fits the time I have

A thin wrapper over `what-now.py` on the Hermes container. The script owns
collecting, filtering, ranking and completing. This skill only translates what
the owner says into arguments and prints the result. Don't re-rank, re-filter or add
items, and never edit the vault notes or Todoist yourself: `done` goes through
the script so the `[x] … ✅ date` tick and the Activity-log line come out exactly once.

Other Todoist changes the owner asks for after a list (promote a backlog item, set or
clear a due date, add a task) go through `todoist-ops.py` in the same scripts
directory, never the API or a copied token: `promote <t-id>… --via claude` (a `t…` backlog task
is promoted in place: label off, out of the Backlog section), `demote <t-id> --via claude`,
`due <t-id> <date|none> --via claude`, `priority <t-id> <1-4> --via claude`, `create …` (an undated
not-now item is `create --backlog …`, never a vault line, which `/now` would not see). Run `--dry-run` first when the
change wasn't spelled out, and relay the JSON it prints. Spec:
`resources/task-system/06-platform.md`.

Examples of this owner's own labels and projects are in `global-inbox/about-the-owner.md` in the vault's side projects folder, if there is one; without it, use the labels the script prints.

## Asking

Parse the request into two flags. Leave out any flag they didn't give:

- **Time** → `--minutes N`. "20m"/"20 minutes" → 20, "an hour" → 60,
  "afternoon" → 240.
- **Device** → `--device laptop|phone|out`. Laptop/computer/Mac → `laptop`,
  phone → `phone`, out/errands/driving → `out`. If they give no device, use
  `laptop`, because they are in a Claude Code session.

```bash
ssh hermes "python3 .hermes/scripts/what-now.py --looked --minutes 20 --device laptop --json"
```

Keep `--looked` on every list the owner asks for (queries too): it records that the owner has
seen the queue, so the 08:00 Digest stays quiet.

The output is JSON: `{minutes, device, untagged, items: [{n, id, title, context,
minutes, priority, due, note, area, source}]}`. Print it as a numbered list in
`n` order, one line per item:

```
1. Renew the car sticker — 10m · @computer · p2 · due YYYY-MM-DD · Todoist/personal
2. Plan the garden beds — 30m · @computer · p1 · Garden
```

Where an item lives: `note` if it has one, otherwise `Todoist/<area>`. Below the
list, give the total minutes. If `untagged` > 0, add one line saying that many
backlog items have no tags yet, so they weren't considered. If a Todoist read
failure comes back on stderr, say the list is backlog-only. An empty list is a
valid answer. Say so in one line.

Keep the `n` → `id` mapping from this output. "done 1 3" refers to it.

## A list the owner wants to keep

The owner wants a view: `gi view --help`, make it, say its name and where it shows. Don't ask where.

## Continue a task

"Continue \<task\>", "pick up \<task\>", "go back to the X task" (in any Claude session
on the Mac) → find its id, then let `task-session` open or show its session:

```bash
task-session find photo book   # lines of "<id>  <title>"; every word must be in the title
task-session continue <id>
```

One match: continue it. Several: ask which. None: say so. Relay what `continue`
prints; if it says there is no session yet, offer `task-session start <id>`.
"Pause X" → `task-session pause <id>`; "link this session to X" →
`task-session link <id>`. Source: the global-inbox repo.

## What's open for X

"What's open for photo book / garage / Family?" is a query, not a time
budget. Map it to one flag and leave out `--minutes` and `--device`:

- **A topic** (a `#tag` on vault lines, or a Todoist label) → `--topic photo-book`.
- **A project** → `--project <todoist-label or note name>`. Resolve a spoken name
  to the note's `todoist-label` first ("garage" → `garage-cleanout`):
  `grep -rh '^todoist-label:' areas/` in the vault, or ask if two fit.
- **An area** (home, work, personal, family, financial) → `--area financial`.
- **"Due this week"** → `--due-by YYYY-MM-DD` (it combines with the others).

```bash
ssh hermes "python3 .hermes/scripts/what-now.py --looked --topic photo-book --json"
```

It lists everything open that matches, vault + Todoist, `@waiting` included.
Print it the same way, marking `@waiting` items, and keep the `n` → `id` mapping.

## Completing

"done 1 3" → look up the ids from the most recent list in this conversation and
run:

```bash
ssh hermes "python3 .hermes/scripts/what-now.py done <id1> <id2>"
```

Relay each output line as is. A `t…` id closes the Todoist task (the 06:00
sweep logs it). Vault backlog lines no longer exist, so
`done` accepts `t…` ids only; a `b…` id comes back as "not a Todoist id". If there is no
list in this conversation yet, or a number isn't on it, ask. Don't guess an id.
If the script says an id is not a Todoist id, the list is stale. Say so and offer to re-run it.
