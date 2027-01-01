# Finishing a step

Read when a step completes, or when the owner stops mid-step. In that case record
where it stopped: that is what makes resuming cheap.

## One fact, one owner

Every fact has exactly one home. Everywhere else links to it (story link, inbox
slug, section name) and does not restate it.

| Fact | Sole owner |
|---|---|
| What happened in a session | that story's session log |
| What was decided, by whom, and still counts, also to leave something as it is | `decisions.md` in the project's folder, by `task-session decide` in the same turn as the answer ("Decisions are in one place" in the skill) |
| Real work with no story yet | "Open work not yet storied": `open-work.md` if the index is split, else the index |
| A small flaw that was seen and left, and that nobody has to decide on | "Open items", same file |
| Where a story stands | its topic, worked out by `task-session projects-at-a-glance`; never typed. Without a topic: the Stories table (`ledger.md` if split, else the index). A table that still has a status column keeps `verified`, `reviewed` and `committed`; a topic shows the last two only as its Review and Release steps, and not every topic has them |
| How to run, deploy or bootstrap the thing | `operations.md` |
| Something the owner must do or answer | a card (`task-session ask`), kept in the record on this Mac. A question for someone else: their sheet or page |
| Raw unshaped input from the owner | inbox, `## FROM NAME` (the owner's) |
| A to-do for the owner's life, not this project | a Todoist **backlog** task: `todoist-ops.py create --backlog --via claude …` on the Hermes container (`_hermes/task-system.md`, Capture rule 2). A working task only if it's dated or the owner is doing it now. Never a vault `## Backlog` line |
| Anything that binds the code | the repo: `ARCHITECTURE.md` / `docs/arch/` |
| Where the next session starts | index, CURRENT POSITION |
| How this workflow works | the `project` skill, not the vault |

- **Write the durable fact once, then link.** The same finding in the position
  block, the open-work table and the story log is the failure mode.
- **Discharging an item means deleting it.** No strikethrough, no summary. The
  vault is in git; `git log -S` finds anything.

## The steps, in this order

Owners first, position block last. Starting with the position block is how it
fills up with narrative.

1. **Tick the story's checklist; append to its session log**: what shipped, what
   was deliberately left, where it stops if unfinished. Ship and promote detail
   goes here.
2. **Is there a rule that binds the code?** Put it in the repo's `ARCHITECTURE.md` /
   `docs/arch/`; who decided it, and when, is in `decisions.md`. A constraint only in the vault is invisible to a one-off task.
3. **Did an environment variable get added, moved or renamed?** Update the table
   in `operations.md`: name, which hosted environments have it, whether a local
   `.env.*` needs it, what consumes it.
4. **Did the session turn up unstoried work?** One row in "Open work not yet
   storied". A small flaw left as it is goes in "Open items". A promise with a day ("check it Friday") is `task-session looks add
   "WORDS" --on DATE`, not only a sentence in a note.
5. **Did a story reach `done`?** `grep -n` its number in `open-work.md` and delete
   every row whose "stays until…" clause is now met. This is the `deploy` lane's
   job at `deployed` → `done`.
6. **Update the story's row** in the Stories table if that has a status column, and
   the Phases table if there is one. No status column: nothing to do here, the topic
   has it. A row is a status, not a log: **Status cell ~200 characters at most**
   (step, promote SHA, version, one clause of why).
7. **Anything needing the owner is a card: `task-session ask <project> …`**, never written by hand, with what
   it blocks and the exact command if there is one (`references/inbox.md`). Say it in the closing
   message as well, but the card is what survives. An answer you dealt with: its line first, then `task-session took <key>`.
8. Update the hub's Status line if the project's overall state changed.
9. **Replace the CURRENT POSITION block. Never skip this.** Fixed fields only:
   phase, active story + step, blocked-on, next, last-touched. Link, don't
   narrate. Replace it wholesale, never append. A hook in the vault may cap
   it at 15 lines. If something won't fit a field, it belongs to another owner.
10. **Delete your `## Lanes in flight` row**, if you added one.
11. **Commit vault and repo separately, with an explicit pathspec. Never `-A`,
    never `-a`, never `git add .` or `git add -N .`**: other lanes have half-written edits in the same vault, and a vault's git can hold private notes, and so can every copy it is pushed to: a blanket add takes both along (a blanket `add -N` marks them, and the next `commit -a` has them). If
    `.git/index.lock` exists, wait and retry; never delete it.

12. **Report, last, also in a session the owner started by hand:**
    `task-session report "<report>" --result "<what came out, one plain sentence>" --left "<what is left, or nothing>"`.
    The step this session joined is ticked once it has reported **and is closed**.
    A step isn't done if the worker is stuck or something of the step is still missing:
    then report with `--unfinished`, and name what is missing in `--left`. The same if
    it isn't live and no Release step comes after it. The newest report counts. Always
    give `--left`. A review whose whole run is still going (`global-inbox test --tell`) says "safe if the whole run passes" in the report
    and doesn't wait. **For a review, `--left` is only what must be fixed before the next step**, not the steps that
    follow: a safe review leaves "nothing", never "install it", or Review stays open. On a small topic without steps, "nothing" there from a session that
    builds makes the topic Done, so write it only if it is true.
    Three things you don't settle yourself but tell the front desk, or run when the owner
    says so: a new order (`topic order NAME …`), blocked
    (`topic blocked NAME "why" [--on NAME [--step N]] [--until DATE]`), a wrong tick
    (`topic step NAME N open`). One wait you do set yourself: **if an approved plan says
    a topic comes after another, or after a step of it, set it before you report.**

A fresh vault clone needs `git config core.hooksPath .githooks` for the hook.

Record only what the next session cannot cheaply rediscover: not file structure,
what the code does, commit history or test names.

## Story size

A story is loaded whole. Aim for **under ~12 KB**. Past that it is usually two
stories: say so with the number and offer to split.

**Never pad a markdown table to align its columns.** Write `| a | b |`, ragged.

## Done or not done

**Done** means this session's owner-writes are all committed and nothing is
mid-air. Judge it against **this session's lane and step**, not the story's full
life:

- `needs-planning` that stopped for the owner's review is **done**.
- `impl` that pushed a commit, with CI running and promote still to come, is
  **done**. Promoting is the `deploy` lane's work.

**Not done** means mid-step with owners unwritten, or waiting on an answer.
